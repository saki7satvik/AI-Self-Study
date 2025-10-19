# Use official Node 20 LTS image
FROM node:20-bullseye-slim AS build

# Set working directory
WORKDIR /app

# Copy dependency files first for caching
COPY package*.json ./

# Install dependencies
RUN npm ci --silent

# Copy source code
COPY . .

# Build the Vite app
RUN npm run build

# -------------------------------
# Production stage: use lightweight server
# -------------------------------
FROM node:20-bullseye-slim AS production
WORKDIR /app

# Install lightweight static server
RUN npm install -g serve --silent

# Copy built assets from previous stage
COPY --from=build /app/dist ./dist

# Expose port 4173 for the serve process
EXPOSE 4173

# Start static server
CMD ["serve", "-s", "dist", "-l", "4173"]
