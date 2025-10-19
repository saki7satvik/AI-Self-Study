"""
Main FastAPI application for streaming quiz generation.
This file provides a WebSocket endpoint that streams incremental token deltas and a final
structured result, plus a few REST endpoints for polling-style job queries.
"""

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, status
from pydantic import BaseModel
import asyncio
import threading
import uuid
import time
import logging
from typing import Dict, Any, Optional

from quiz_generator import generate_mcqs, stream_generate_mcqs
from models import MCQResponseList, MCQInDB, MCQUpdate
from datetime import datetime


logger = logging.getLogger("quiz_backend")
logging.basicConfig(level=logging.INFO)

app = FastAPI()

# Simple in-memory job store and subscriber lists
jobs: Dict[str, Dict[str, Any]] = {}
jobs_lock = asyncio.Lock()
subscribers: Dict[str, list] = {}
subscribers_lock = asyncio.Lock()
job_stop_events: Dict[str, threading.Event] = {}

# Timeouts (seconds)
TIMEOUT_SECONDS = 120
INACTIVITY_TIMEOUT_SECONDS = 30


class TopicRequest(BaseModel):
    topic: str


async def notify_subscribers(job_id: str, payload: Dict[str, Any]):
    """Push a payload to all registered subscriber queues for a job."""
    async with subscribers_lock:
        queues = list(subscribers.get(job_id, []))

    for q in queues:
        try:
            # best-effort; don't block other subscribers if one fails
            await q.put(payload)
        except Exception:
            logger.debug("Failed to notify a subscriber for job %s", job_id)


async def update_quiz_doc_by_job(job_id: str, data: Dict[str, Any]):
    """Placeholder for DB persistence. Currently a no-op so the code can run without DB deps."""
    return


def _ensure_result_list(job: Dict[str, Any]) -> list:
    """Return the job's result as a mutable list of MCQInDB-like dicts.

    The job['result'] may be a pydantic model, a list of dicts, or None.
    This helper normalizes it to a list of dicts for easy in-memory updates.
    """
    res = job.get("result")
    if res is None:
        return []
    if hasattr(res, "model_dump"):
        return res.model_dump().get("mcqs", [])
    # assume it's already a dict/list structure
    if isinstance(res, dict) and "mcqs" in res:
        return res["mcqs"]
    if isinstance(res, list):
        return res
    return []


def _apply_mcq_update(mcq: dict, patch: MCQUpdate, editor: Optional[str] = None) -> dict:
    """Apply a MCQUpdate to a mcq dict (in-place) and return the updated dict.

    Handles optimistic concurrency if patch.expected_version is provided, updates
    'version', 'updated_at', and appends a shallow snapshot to 'history'.
    """
    # verify expected_version
    if patch.expected_version is not None:
        if mcq.get("version") != patch.expected_version:
            raise ValueError("version_mismatch")

    # take snapshot for history
    snapshot = {
        "id": mcq.get("id"),
        "question": mcq.get("question"),
        "options": mcq.get("options"),
        "answer": mcq.get("answer"),
        "explanation": mcq.get("explanation"),
        "version": mcq.get("version"),
        "updated_at": mcq.get("updated_at"),
    }
    history = mcq.get("history") or []
    history.append(snapshot)

    # apply patch fields
    if patch.question is not None:
        mcq["question"] = patch.question
    if patch.options is not None:
        mcq["options"] = patch.options
    if patch.answer is not None:
        mcq["answer"] = patch.answer
    if patch.explanation is not None:
        mcq["explanation"] = patch.explanation

    # bump version and timestamps
    mcq["version"] = (mcq.get("version") or 0) + 1
    mcq["updated_at"] = datetime.utcnow()
    mcq["history"] = history
    if editor:
        mcq["last_edited_by"] = editor

    return mcq


async def _run_generation(job_id: str, topic: str):
    """Run a non-streaming generation in a background task and update the job store."""
    try:
        mcqs = await asyncio.to_thread(generate_mcqs, topic)
        result = mcqs.model_dump(mode='json') if hasattr(mcqs, "model_dump") else mcqs
        async with jobs_lock:
            job = jobs.get(job_id)
            if job and job.get("status") == "pending":
                job["status"] = "complete"
                job["result"] = result
                job["error"] = None

        await update_quiz_doc_by_job(job_id, {"status": "complete", "mcqs": result})
        await notify_subscribers(job_id, {"type": "job_update", "job_id": job_id, "status": "complete", "result": result})
    except Exception as e:
        logger.exception("Background generation failed for %s", job_id)
        async with jobs_lock:
            job = jobs.get(job_id)
            if job:
                job["status"] = "failed"
                job["error"] = str(e)
        await notify_subscribers(job_id, {"type": "job_update", "job_id": job_id, "status": "failed", "error": str(e)})


@app.post("/api/generate-quiz", response_model=MCQResponseList)
async def generate_quiz(request: TopicRequest):
    topic = request.topic.strip()
    if not topic:
        raise HTTPException(status_code=400, detail="Topic cannot be empty")

    mcqs = await asyncio.to_thread(generate_mcqs, topic)
    return mcqs


@app.post("/api/generate-quiz-async", status_code=status.HTTP_202_ACCEPTED)
async def generate_quiz_async(request: TopicRequest):
    topic = request.topic.strip()
    if not topic:
        raise HTTPException(status_code=400, detail="Topic cannot be empty")

    job_id = str(uuid.uuid4())
    async with jobs_lock:
        jobs[job_id] = {"status": "pending", "result": None, "error": None}

    asyncio.create_task(_run_generation(job_id, topic))
    return {"job_id": job_id, "status": "pending"}


@app.get("/api/quiz/{job_id}")
async def get_quiz_job(job_id: str):
    async with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")

        result = job["result"]
        if hasattr(result, "model_dump"):
            result = result.model_dump(mode='json')

        return {"job_id": job_id, "status": job["status"], "result": result, "error": job["error"]}


    @app.get("/api/quiz/{job_id}/question/{question_id}")
    async def get_question(job_id: str, question_id: str):
        """Fetch a single question by its server-generated id from a job result."""
        async with jobs_lock:
            job = jobs.get(job_id)
            if not job:
                raise HTTPException(status_code=404, detail="Job not found")

            mcqs = _ensure_result_list(job)
            for mcq in mcqs:
                if mcq.get("id") == question_id:
                    return mcq

        raise HTTPException(status_code=404, detail="Question not found")


    @app.patch("/api/quiz/{job_id}/question/{question_id}")
    async def patch_question(job_id: str, question_id: str, patch: MCQUpdate):
        """Apply a partial update to a question within a job's result.

        Uses optimistic concurrency if patch.expected_version is provided.
        """
        async with jobs_lock:
            job = jobs.get(job_id)
            if not job:
                raise HTTPException(status_code=404, detail="Job not found")

            mcqs = _ensure_result_list(job)
            for i, mcq in enumerate(mcqs):
                if mcq.get("id") == question_id:
                    try:
                        updated = _apply_mcq_update(mcq, patch)
                    except ValueError as ve:
                        if str(ve) == "version_mismatch":
                            raise HTTPException(status_code=409, detail="Version mismatch")
                        raise HTTPException(status_code=400, detail=str(ve))

                    # write back the updated mcqs into job result structure
                    # job['result'] might be a pydantic model or dict; normalize to dict
                    if hasattr(job.get("result"), "model_dump"):
                        res = job["result"].model_dump()
                        res_mcqs = res.get("mcqs", [])
                        res_mcqs[i] = updated
                        res["mcqs"] = res_mcqs
                        job["result"] = res
                    else:
                        # assume list or dict
                        if isinstance(job.get("result"), dict) and "mcqs" in job["result"]:
                            job["result"]["mcqs"][i] = updated
                        elif isinstance(job.get("result"), list):
                            job["result"][i] = updated
                        else:
                            # fallback: replace with list
                            job["result"] = [updated]

                    # persist and notify
                    await update_quiz_doc_by_job(job_id, {"status": job.get("status"), "mcqs": job.get("result")})
                    await notify_subscribers(job_id, {"type": "job_update", "job_id": job_id, "status": job.get("status"), "result": job.get("result")})

                    return updated

        raise HTTPException(status_code=404, detail="Question not found")


@app.get("/")
async def root():
    return {"message": "Quiz Generator API is running"}


@app.websocket("/ws/generate-quiz")
async def ws_generate_quiz(ws: WebSocket):
    """WebSocket endpoint to stream MCQ generation.

    Protocol:
      - Client opens WS and sends {"topic": "..."} as the first message.
      - Server replies with {"type": "job_started", "job_id": "..."}.
      - Server streams {"type": "delta", "delta": "..."} events while generating.
      - On final parse server sends {"type": "result", "result": {...}}.
      - Server also sends job update payloads via notify_subscribers with type "job_update".
      - On error server sends {"type":"error", "error": "...", "job_id": "..."}.
    """
    await ws.accept()
    logger.info("WebSocket accepted from client")
    job_id = str(uuid.uuid4())

    async with jobs_lock:
        jobs[job_id] = {"status": "pending", "result": None, "error": None}

    stop_event = threading.Event()
    job_stop_events[job_id] = stop_event

    try:
        await ws.send_json({"type": "job_started", "job_id": job_id})
        logger.info("Sent job_started ack for %s", job_id)
    except Exception:
        logger.debug("Failed to send job_started ack for %s", job_id)

    loop = asyncio.get_running_loop()
    q: asyncio.Queue = asyncio.Queue(maxsize=1000)

    # Expect initial message with topic in JSON format: {"topic": "..."}
    try:
        try:
            data = await asyncio.wait_for(ws.receive_json(), timeout=10)
        except asyncio.TimeoutError:
            error_msg = "No initial message received within 10 seconds"
            async with jobs_lock:
                job = jobs.get(job_id)
                if job and job.get("status") == "pending":
                    job["status"] = "failed"
                    job["error"] = error_msg
            payload = {"type": "job_update", "job_id": job_id, "status": "failed", "error": error_msg}
            await notify_subscribers(job_id, payload)
            try:
                await ws.send_json({"type": "error", "error": error_msg, "job_id": job_id})
            except Exception:
                pass
            return
        except Exception as e:
            error_msg = f"Invalid JSON message: {e}"
            async with jobs_lock:
                job = jobs.get(job_id)
                if job and job.get("status") == "pending":
                    job["status"] = "failed"
                    job["error"] = error_msg
            payload = {"type": "job_update", "job_id": job_id, "status": "failed", "error": error_msg}
            await notify_subscribers(job_id, payload)
            try:
                await ws.send_json({"type": "error", "error": error_msg, "job_id": job_id})
            except Exception:
                pass
            return

        logger.info("Initial WS message for job %s: %s", job_id, data)

        topic = (data.get("topic") or "").strip()
        if not topic:
            error_msg = "Topic field is required and cannot be empty"
            async with jobs_lock:
                job = jobs.get(job_id)
                if job and job.get("status") == "pending":
                    job["status"] = "failed"
                    job["error"] = error_msg
            payload = {"type": "job_update", "job_id": job_id, "status": "failed", "error": error_msg}
            await notify_subscribers(job_id, payload)
            try:
                await ws.send_json({"type": "error", "error": error_msg, "job_id": job_id})
            except Exception:
                pass
            return
    except WebSocketDisconnect:
        logger.info("Client disconnected before sending topic for job %s", job_id)
        async with jobs_lock:
            job = jobs.get(job_id)
            if job and job.get("status") == "pending":
                job["status"] = "failed"
                job["error"] = "Client disconnected"
        return
    except Exception as e:
        logger.exception("Failed to receive/parse topic for job %s: %s", job_id, e)
        async with jobs_lock:
            job = jobs.get(job_id)
            if job and job.get("status") == "pending":
                job["status"] = "failed"
                job["error"] = f"Failed to process initial message: {e}"
        payload = {"type": "job_update", "job_id": job_id, "status": "failed", "error": str(e)}
        await notify_subscribers(job_id, payload)
        try:
            await ws.send_json({"type": "error", "error": str(e), "job_id": job_id})
        except Exception:
            pass
        return

    # Producer thread: run blocking generator and enqueue chunks to asyncio.Queue
    def producer(local_topic: str, stop_evt: threading.Event):
        try:
            logger.info("Producer: calling stream_generate_mcqs for topic=%s", local_topic)
            for chunk in stream_generate_mcqs(local_topic, stop_evt):
                chunk_type = chunk.get('type', 'unknown') if isinstance(chunk, dict) else 'unknown'
                logger.info("Producer: received chunk type=%s", chunk_type)
                if stop_evt.is_set():
                    logger.info("Producer: stop event set, breaking for topic=%s", local_topic)
                    break
                try:
                    fut = asyncio.run_coroutine_threadsafe(q.put(chunk), loop)
                    fut.result()
                    logger.info("Producer: enqueued chunk type=%s for %s", chunk_type, local_topic)
                except Exception as exc:
                    logger.warning("Failed to enqueue chunk for %s: %s", local_topic, exc)
                    try:
                        asyncio.run_coroutine_threadsafe(q.put({"type": "error", "error": str(exc)}), loop).result()
                    except Exception:
                        logger.debug("Failed to enqueue error marker for %s", local_topic)
                    break

            # final marker
            try:
                asyncio.run_coroutine_threadsafe(q.put({"type": "stream_finished"}), loop).result()
                logger.info("Producer: enqueued stream_finished for %s", local_topic)
            except Exception:
                logger.debug("Failed to enqueue final marker for %s", local_topic)
        except Exception as exc:
            logger.exception("Producer exception for %s: %s", local_topic, exc)
            try:
                asyncio.run_coroutine_threadsafe(q.put({"type": "error", "error": str(exc)}), loop).result()
            except Exception:
                logger.debug("Failed to enqueue exception marker for %s", local_topic)

    logger.info("Starting producer thread for job %s topic=%s", job_id, topic)
    producer_thread = threading.Thread(target=producer, args=(topic, stop_event), daemon=True)
    producer_thread.start()

    # Combined watchdog for both overall timeout and inactivity
    last_activity = {"t": time.monotonic()}
    
    async def combined_watchdog():
        """Monitor both overall timeout and inactivity timeout."""
        start_time = time.monotonic()
        try:
            while True:
                await asyncio.sleep(1)
                if stop_event.is_set():
                    break
                
                elapsed = time.monotonic() - start_time
                inactive_duration = time.monotonic() - last_activity["t"]
                
                # Check overall timeout
                if elapsed > TIMEOUT_SECONDS:
                    error_msg = f"Generation timed out after {TIMEOUT_SECONDS} seconds"
                    async with jobs_lock:
                        job = jobs.get(job_id)
                        if job and job.get("status") == "pending":
                            job["status"] = "failed"
                            job["error"] = error_msg
                    payload = {"type": "job_update", "job_id": job_id, "status": "failed", "error": error_msg}
                    await notify_subscribers(job_id, payload)
                    try:
                        await ws.send_json(payload)
                    except Exception:
                        pass
                    stop_event.set()
                    break
                
                # Check inactivity timeout
                if inactive_duration > INACTIVITY_TIMEOUT_SECONDS:
                    error_msg = f"Inactivity timeout: no output for {INACTIVITY_TIMEOUT_SECONDS} seconds"
                    async with jobs_lock:
                        job = jobs.get(job_id)
                        if job and job.get("status") == "pending":
                            job["status"] = "failed"
                            job["error"] = error_msg
                    payload = {"type": "job_update", "job_id": job_id, "status": "failed", "error": error_msg}
                    await notify_subscribers(job_id, payload)
                    try:
                        await q.put({"type": "error", "error": error_msg})
                    except Exception:
                        pass
                    try:
                        await ws.send_json(payload)
                    except Exception:
                        pass
                    stop_event.set()
                    break
        except asyncio.CancelledError:
            return

    watchdog_task = asyncio.create_task(combined_watchdog())

    # Consumer loop
    try:
        while True:
            msg = await q.get()
            typ = msg.get("type")
            logger.info("Consumer: received message type=%s for job=%s", typ, job_id)

            # refresh last activity timestamp so inactivity watcher doesn't fire
            # Backend now streams raw token deltas only; frontend is responsible for
            # parsing questions/options/explanations from the streamed text.
            if typ in ("delta", "result"):
                last_activity["t"] = time.monotonic()

            if typ == "delta":
                try:
                    await ws.send_json({"type": "delta", "delta": msg.get("delta"), "job_id": job_id})
                except Exception:
                    stop_event.set()
                    break
                continue

            # "question" events are no longer produced by the backend generator.
            # Frontend will parse streamed tokens into structured MCQs.

            if typ == "error":
                async with jobs_lock:
                    job = jobs.get(job_id)
                    if job and job.get("status") == "pending":
                        job["status"] = "failed"
                        job["error"] = msg.get("error")
                payload = {"type": "job_update", "job_id": job_id, "status": "failed", "error": msg.get("error")}
                await notify_subscribers(job_id, payload)
                try:
                    await ws.send_json({"type": "error", "error": msg.get("error"), "job_id": job_id})
                except Exception:
                    pass
                break

            if typ == "result":
                res = msg.get("result")
                if hasattr(res, "model_dump"):
                    res = res.model_dump(mode='json')  # mode='json' serializes datetime to ISO strings

                logger.info("Consumer: processing result message, preparing to send to client")

                async with jobs_lock:
                    job = jobs.get(job_id)
                    if job and job.get("status") == "pending":
                        job["status"] = "complete"
                        job["result"] = res
                        job["error"] = None

                payload = {"type": "job_update", "job_id": job_id, "status": "complete", "result": res}
                await notify_subscribers(job_id, payload)
                try:
                    await update_quiz_doc_by_job(job_id, {"status": "complete", "mcqs": res})
                except Exception:
                    logger.debug("Failed to persist quiz doc for job %s", job_id)
                
                # Send result to client via WebSocket
                try:
                    logger.info("Consumer: sending result to WebSocket client for job=%s", job_id)
                    await ws.send_json({"type": "result", "result": res, "job_id": job_id})
                    logger.info("Consumer: successfully sent result to client for job=%s", job_id)
                except Exception as e:
                    logger.error("Consumer: FAILED to send result to client for job=%s: %s", job_id, e)
                
                # Send completion marker
                try:
                    logger.info("Consumer: sending completion marker for job=%s", job_id)
                    await ws.send_json({"type": "complete", "job_id": job_id})
                    logger.info("Consumer: sent completion marker for job=%s", job_id)
                except Exception as e:
                    logger.error("Consumer: FAILED to send completion marker for job=%s: %s", job_id, e)
                
                break

            if typ == "stream_finished":
                async with jobs_lock:
                    job = jobs.get(job_id)
                    if job and job.get("status") == "pending":
                        job["status"] = "failed"
                        job["error"] = "Stream finished without final result"
                payload = {"type": "job_update", "job_id": job_id, "status": "failed", "error": "Stream finished without final result"}
                await notify_subscribers(job_id, payload)
                try:
                    await ws.send_json(payload)
                except Exception:
                    pass
                break

            logger.debug("Unknown WS message type for job %s: %s", job_id, typ)

    except WebSocketDisconnect:
        logger.info("WebSocket disconnected for job %s", job_id)
        stop_event.set()
    except Exception as e:
        logger.exception("WebSocket handler error for job %s: %s", job_id, e)
        async with jobs_lock:
            job = jobs.get(job_id)
            if job and job.get("status") == "pending":
                job["status"] = "failed"
                job["error"] = str(e)
        await notify_subscribers(job_id, {"type": "job_update", "job_id": job_id, "status": "failed", "error": str(e)})
        try:
            await ws.send_json({"type": "error", "error": str(e), "job_id": job_id})
        except Exception:
            pass
        stop_event.set()
    finally:
        try:
            watchdog_task.cancel()
        except Exception:
            pass
        stop_event.set()
        job_stop_events.pop(job_id, None)
        try:
            await ws.close()
        except Exception:
            pass


@app.websocket("/ws/job/{job_id}")
async def ws_job_updates(ws: WebSocket, job_id: str):
    """Clients connect here to receive a one-shot job completion notification."""
    await ws.accept()
    queue: asyncio.Queue = asyncio.Queue()

    async with jobs_lock:
        job = jobs.get(job_id)
        if job and job.get("status") in ("complete", "failed"):
            result = job.get("result")
            if hasattr(result, "model_dump"):
                result = result.model_dump(mode='json')
            await ws.send_json({"type": "job_update", "job_id": job_id, "status": job["status"], "result": result, "error": job.get("error")})
            try:
                await ws.close()
            except Exception:
                pass
            return

    async with subscribers_lock:
        subscribers.setdefault(job_id, []).append(queue)

    try:
        payload = await queue.get()
        await ws.send_json(payload)
    except WebSocketDisconnect:
        logger.info("Job-subscriber websocket disconnected for job %s", job_id)
    finally:
        async with subscribers_lock:
            lst = subscribers.get(job_id)
            if lst and queue in lst:
                lst.remove(queue)
                if not lst:
                    subscribers.pop(job_id, None)
        try:
            await ws.close()
        except Exception:
            pass
