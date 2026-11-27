FROM node:24-alpine
WORKDIR /ui
COPY package*.json ./
RUN npm ci --no-audit --no-fund && npm cache clean --force
COPY . .
RUN npm run build && mkdir -p /ui/node_modules/.vite-temp && chown node:node /ui/node_modules/.vite-temp
ENV API_PROXY=http://api:8000
USER node
EXPOSE 5173
CMD ["npm", "run", "preview", "--", "--host", "0.0.0.0", "--port", "5173", "--strictPort"]
