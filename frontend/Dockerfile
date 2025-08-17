# Simple single-stage build
FROM public.ecr.aws/docker/library/node:18-alpine

WORKDIR /app

# Copy package files
COPY package*.json ./
RUN npm install

# Copy all source code
COPY . .

# Build the Next.js app
RUN npm run build

EXPOSE 3000

# Use npm start for production
CMD ["npm", "run", "start"]