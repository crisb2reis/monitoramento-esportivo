// Sobe a versão final do frontend, como no Docker. Rode "next build" antes.
import { cpSync } from 'node:fs';

const pasta = new URL('../../.next/', import.meta.url);
cpSync(new URL('static', pasta), new URL('standalone/.next/static', pasta), { recursive: true });
await import(new URL('standalone/server.js', pasta).href);
