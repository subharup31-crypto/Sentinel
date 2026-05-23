FROM node:18-alpine AS base

WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

COPY . .

# Build Next.js
ENV NEXT_PUBLIC_BACKEND_URL=http://localhost:8000
ENV NEXT_PUBLIC_WS_URL=ws://localhost:8000/ws
RUN npm run build

EXPOSE 3000
CMD ["npm", "start"]
