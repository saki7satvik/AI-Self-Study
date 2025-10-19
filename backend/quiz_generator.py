import os
import uuid
import logging
from typing import Generator, Dict, Any, Optional
import threading
import json
import re

from openai import OpenAI
from dotenv import load_dotenv
from models import MCQResponseList, MCQCreateList, MCQInDB
from datetime import datetime

load_dotenv()

# Logging config
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


def generate_mcqs(topic: str) -> MCQResponseList:
    """
    Generate MCQs for a given topic.
    Returns MCQResponseList with unique IDs for each MCQ.
    """
    try:
        # Ask the model to return content-only MCQs (no server ids). We'll map to
        # MCQInDB here so the server controls ids/timestamps/versions.
        response = client.responses.parse(
            model="gpt-4o-mini",
            input=f"Generate 10 MCQs on the topic: {topic}. "
                  "Each MCQ must have a question, 4 options, "
                  "the correct answer, and a short explanation. Return JSON list with 'mcqs' key.",
            text_format=MCQCreateList,
        )

        mcq_create_list = response.output_parsed
        if not hasattr(mcq_create_list, "mcqs") or not isinstance(mcq_create_list.mcqs, list):
            raise ValueError("Invalid parsed output format from model")

        # Convert AI-produced content into server-controlled MCQInDB objects
        now = datetime.utcnow()
        mcqs_in_db = []
        for mcq in mcq_create_list.mcqs:
            mcq_db = MCQInDB(
                question=mcq.question,
                options=mcq.options,
                answer=mcq.answer,
                explanation=mcq.explanation,
                created_at=now,
                updated_at=now,
            )
            mcqs_in_db.append(mcq_db)

        return MCQResponseList(mcqs=mcqs_in_db)

    except Exception as e:
        logger.exception("Error generating MCQs")
        return MCQResponseList(mcqs=[])


def stream_generate_mcqs(topic: str, stop_evt: Optional[threading.Event] = None) -> Generator[Dict[str, Any], None, None]:
    """
    Streams MCQ generation with structured output.
    
    Protocol:
    1. Emit 'delta' events during generation (for progress UI feedback)
    2. Parse final response as MCQCreateList (validates structure)
    3. Enrich each MCQCreate with server metadata → MCQInDB
    4. Emit 'result' with structured MCQResponseList
    
    The AI generates content-only (MCQCreate), backend adds metadata (IDs, timestamps, versions).
    Frontend receives fully-formed MCQInDB objects ready for display/storage.
    """
    try:
        buffer = ""
        logger.info(f"Starting structured streaming for topic: {topic}")
        
        with client.responses.stream(
            model="gpt-4o-mini",
            instructions=(
                f"Generate 10 multiple choice questions about '{topic}'. "
                f"For each question provide: question text, 4 options (as array), "
                f"correct answer, and explanation. "
                f"Return ONLY valid JSON with structure: {{\"mcqs\": [...]}}. "
                f"Each MCQ object must have: question, options, answer, explanation. "
                f"Do not include any text before or after the JSON."
            ),
            input=topic,
        ) as stream:
            
            for event in stream:
                # Check stop signal
                if stop_evt and stop_evt.is_set():
                    logger.info(f"Stop event set for topic: {topic}")
                    yield {"type": "error", "error": "Generation cancelled by user"}
                    return
                
                # Stream text deltas for progress indication
                if event.type == "response.output_text.delta":
                    delta = event.delta
                    buffer += delta
                    # Emit delta for frontend progress UI (optional)
                    yield {"type": "delta", "delta": delta}
                
                elif event.type == "response.error":
                    logger.error(f"OpenAI error for topic {topic}: {event.error}")
                    yield {"type": "error", "error": str(event.error)}
                    return
            
            # Get final response
            final_response = stream.get_final_response()
            if not final_response or not hasattr(final_response, 'output_text'):
                logger.error(f"No final response from OpenAI for topic: {topic}")
                yield {"type": "error", "error": "No response from AI"}
                return
            
            final_text = final_response.output_text or buffer
            if not final_text.strip():
                logger.error(f"Empty response from OpenAI for topic: {topic}")
                yield {"type": "error", "error": "Empty response from AI"}
                return
            
            logger.info(f"Parsing final response for topic: {topic} ({len(final_text)} chars)")
            
            # Parse as structured MCQCreateList (validates structure)
            try:
                mcq_create_list = MCQCreateList.model_validate_json(final_text)
                logger.info(f"Successfully parsed {len(mcq_create_list.mcqs)} MCQs")
            except Exception as parse_error:
                logger.warning(f"Initial parse failed: {parse_error}, attempting fallback")
                
                # Fallback: try to extract JSON from text using regex
                try:
                    # Look for JSON object with "mcqs" key
                    json_match = re.search(
                        r'\{[^{}]*"mcqs"[^{}]*:\s*\[.*?\]\s*\}',
                        final_text,
                        re.DOTALL
                    )
                    if json_match:
                        json_str = json_match.group(0)
                        mcq_create_list = MCQCreateList.model_validate_json(json_str)
                        logger.info(f"Fallback parse successful: {len(mcq_create_list.mcqs)} MCQs")
                    else:
                        raise ValueError("No valid JSON structure found in response")
                except Exception as fallback_error:
                    logger.error(f"Fallback parse also failed: {fallback_error}")
                    logger.debug(f"Response text: {final_text[:500]}...")
                    yield {
                        "type": "error",
                        "error": f"Failed to parse AI response: {str(parse_error)}"
                    }
                    return
            
            # Validate we got some MCQs
            if not mcq_create_list.mcqs or len(mcq_create_list.mcqs) == 0:
                logger.error(f"No MCQs in parsed response for topic: {topic}")
                yield {"type": "error", "error": "AI returned no questions"}
                return
            
            # Enrich with server metadata (IDs, timestamps, versions)
            now = datetime.utcnow()
            mcqs_in_db = []
            
            for mcq_create in mcq_create_list.mcqs:
                # Create MCQInDB with server-controlled metadata
                # AI provides: question, options, answer, explanation
                # Server adds: id, created_at, updated_at, version, history, last_edited_by
                mcq_db = MCQInDB(
                    # Content from AI (MCQCreate)
                    question=mcq_create.question,
                    options=mcq_create.options,
                    answer=mcq_create.answer,
                    explanation=mcq_create.explanation,
                    # Server metadata (NOT from AI)
                    id=str(uuid.uuid4()),
                    created_at=now,
                    updated_at=now,
                    version=1,
                    history=None,
                    last_edited_by=None
                )
                mcqs_in_db.append(mcq_db)
            
            # Send final structured result
            result = MCQResponseList(mcqs=mcqs_in_db)
            logger.info(f"Successfully generated {len(mcqs_in_db)} MCQs for topic: {topic}")
            
            yield {
                "type": "result",
                "result": result.model_dump(mode='json')  # mode='json' serializes datetime to ISO strings
            }
    
    except Exception as e:
        logger.exception(f"Unexpected error in stream_generate_mcqs for topic: {topic}")
        yield {"type": "error", "error": str(e)}

def stream_generate_mcqs_progressive(topic: str, stop_evt: Optional[threading.Event] = None) -> Generator[Dict[str, Any], None, None]:
    """
    Streams MCQs individually as they are generated.
    Yields each complete MCQ immediately for progressive UI rendering.
    """
    try:
        with client.responses.stream(
            model="gpt-4o-mini",
            input=[
                {"role": "system", "content": "Generate 10 MCQs one at a time."},
                {"role": "user", "content": f"Topic: {topic}"}
            ],
            text_format=MCQCreateList,
        ) as stream:
            
            last_count = 0
            
            for event in stream:
                if stop_evt and stop_evt.is_set():
                    yield {"type": "error", "error": "Generation stopped"}
                    break
                
                # Track progress by checking how many MCQs are complete
                if event.type == "response.output_text.delta":
                    # Try to parse current state
                    try:
                        # Access the snapshot to get partially complete data
                        if hasattr(stream, 'get_final_response'):
                            # Get current accumulated data
                            current = stream.response
                            if current and hasattr(current, 'output_text'):
                                # Parse accumulated JSON so far
                                partial_data = json.loads(current.output_text)
                                
                                if 'mcqs' in partial_data:
                                    current_count = len(partial_data['mcqs'])
                                    
                                    # New MCQ completed - send it immediately!
                                    if current_count > last_count:
                                        new_mcq = partial_data['mcqs'][last_count]
                                        
                                        # Convert to MCQInDB
                                        mcq_db = MCQInDB(
                                            question=new_mcq['question'],
                                            options=new_mcq['options'],
                                            answer=new_mcq['answer'],
                                            explanation=new_mcq['explanation'],
                                            created_at=datetime.utcnow(),
                                            updated_at=datetime.utcnow(),
                                        )
                                        
                                        yield {
                                            "type": "mcq_complete",
                                            "mcq": mcq_db.model_dump(),
                                            "index": last_count
                                        }
                                        
                                        last_count = current_count
                    except json.JSONDecodeError:
                        # Still streaming, JSON not complete yet
                        pass
                    except Exception as e:
                        logger.debug("Parsing error (expected during streaming): %s", e)
            
            # Final result with all MCQs
            final = stream.get_final_response()
            if final and final.output_parsed:
                result = MCQResponseList(mcqs=[
                    MCQInDB(
                        question=mcq.question,
                        options=mcq.options,
                        answer=mcq.answer,
                        explanation=mcq.explanation,
                        created_at=datetime.utcnow(),
                        updated_at=datetime.utcnow()
                    ) for mcq in final.output_parsed.mcqs
                ])
                yield {"type": "result", "result": result.model_dump()}
                
    except Exception as e:
        logger.exception("Error in progressive streaming")
        yield {"type": "error", "error": str(e)}
