import { createHash, timingSafeEqual } from 'node:crypto';

const PAGE = 50;
const MAX_TEXT = 20000;
const hash = text => createHash('sha256').update(text).digest();

const json = (data, status = 200) =>
  Response.json(data, { status, headers: { 'Cache-Control': 'no-store' } });

const text = value => (typeof value === 'string' ? value.trim().slice(0, MAX_TEXT) : '');

const id = value => (/^\d{1,9}$/.test(value ?? '') ? Number(value) : null);

/** sql is a tagged template that resolves to an array of rows. */
export function createHandler(sql, key) {
  if (!key || key.length < 32) throw new Error('JARVIS_MEMORY_KEY must be at least 32 characters');
  const expected = hash(`Bearer ${key}`);
  let tables;

  const createTables = async () => {
    await sql`create table if not exists turns (
      id serial primary key, at timestamptz not null default now(), said text not null, reply text not null)`;
    await sql`create table if not exists memories (
      id serial primary key, at timestamptz not null default now(), fact text not null unique)`;
  };

  async function read(params) {
    const q = text(params.get('q'));
    const memories = await sql`select id, at, fact from memories order by id desc limit 200`;
    if (q) {
      // Any word may match, best matches first
      const turns = await sql`
        select id, at, said, reply
        from turns, (select replace(plainto_tsquery('english', ${q})::text, ' & ', ' | ')::tsquery as query) search
        where to_tsvector('english', said || ' ' || reply) @@ query
        order by ts_rank(to_tsvector('english', said || ' ' || reply), query) desc, id desc
        limit ${PAGE}`;
      return json({ memories, turns });
    }
    const before = id(params.get('before')) ?? 2147483647;
    const turns = await sql`
      select id, at, said, reply from turns where id < ${before} order by id desc limit ${PAGE}`;
    return json({ memories, turns });
  }

  async function write(request) {
    const body = await request.json().catch(() => null);
    const fact = text(body?.fact);
    if (fact) {
      const [row] = await sql`
        insert into memories (fact) values (${fact})
        on conflict (fact) do update set at = now() returning id`;
      return json(row, 201);
    }
    const said = text(body?.said);
    const reply = text(body?.reply);
    if (!said && !reply) return json({ error: 'Send a fact, or what was said and the reply.' }, 400);
    const [row] = await sql`insert into turns (said, reply) values (${said}, ${reply}) returning id`;
    return json(row, 201);
  }

  async function remove(params) {
    const memory = id(params.get('memory'));
    const turn = id(params.get('turn'));
    if (memory === null && turn === null) return json({ error: 'Say which memory or turn to delete.' }, 400);
    const rows = memory !== null
      ? await sql`delete from memories where id = ${memory} returning id`
      : await sql`delete from turns where id = ${turn} returning id`;
    return rows.length ? json(rows[0]) : json({ error: 'Not found.' }, 404);
  }

  return async function handle(request) {
    if (!timingSafeEqual(hash(request.headers.get('authorization') ?? ''), expected)) {
      return json({ error: 'Wrong or missing key.' }, 401);
    }
    try {
      await (tables ??= createTables());
      const params = new URL(request.url).searchParams;
      if (request.method === 'GET') return await read(params);
      if (request.method === 'POST') return await write(request);
      if (request.method === 'DELETE') return await remove(params);
      return json({ error: 'Method not allowed.' }, 405);
    } catch (error) {
      tables = undefined;
      console.error(error);
      return json({ error: 'The database could not be reached.' }, 500);
    }
  };
}
