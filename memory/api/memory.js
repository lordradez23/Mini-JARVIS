import { neon } from '@neondatabase/serverless';
import { createHandler } from '../lib/handler.js';

let handler;

export default {
  fetch(request) {
    handler ??= createHandler(neon(process.env.DATABASE_URL), process.env.JARVIS_MEMORY_KEY);
    return handler(request);
  },
};
