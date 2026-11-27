import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), ['API_PROXY', 'AGENTS_PROXY']);
  const upstream = (target) => ({
      target,
      changeOrigin: true,
      configure(server) {
        server.on('error', (_error, _request, response) => {
          if (!response || response.headersSent || typeof response.writeHead !== 'function') return;
          response.writeHead(503, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
          response.end(JSON.stringify({ code: 'case_service_unreachable' }));
        });
      },
    });
  const proxy = {
    '/api/agents': upstream(process.env.AGENTS_PROXY || env.AGENTS_PROXY || 'http://127.0.0.1:8792'),
    '/api': upstream(process.env.API_PROXY || env.API_PROXY || 'http://127.0.0.1:8791'),
  };
  const network = { host: '127.0.0.1', port: 5173, strictPort: true, proxy };
  const protectReply = server => {
    const port=Number(process.env.UPLOAD_INBOX_PORT || 8026);
    server.middlewares.use('/inbox-reply',(_request,response,next)=>{
      response.setHeader('Content-Security-Policy',`frame-ancestors http://127.0.0.1:${port} http://localhost:${port}`);
      response.setHeader('Referrer-Policy','no-referrer');
      next();
    });
  };
  return { plugins: [react(),{name:'inbox-reply-frame',configureServer:protectReply,configurePreviewServer:protectReply}], server: network, preview: network };
});
