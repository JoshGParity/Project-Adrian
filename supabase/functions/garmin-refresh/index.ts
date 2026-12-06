// deno-lint-ignore-file no-explicit-any
// The report's refresh button: start a Garmin pull, then report how it's going.
import postgres from 'https://deno.land/x/postgresjs@v3.4.5/mod.js';

const WORKFLOW = 'garmin-refresh.yml';
const TRIGGERED_BY = 'report refresh button';
const REPO = 'JoshGParity/Project-Adrian';
const PAGE_ORIGIN = 'https://joshgparity.github.io';
const WAIT_MINUTES = 10;
const NO_RUN_SECONDS = 120;

const sql = postgres(Deno.env.get('SUPABASE_DB_URL')!, {max: 1});

Deno.serve(async (req) => {
  if (req.method === 'OPTIONS') {
    return reply(204, null);
  }

  // Only the report page may press the button.
  const origin = req.headers.get('origin');
  if (origin !== PAGE_ORIGIN) {
    return reply(403, {error: 'Not allowed'});
  }

  try {
    if (req.method === 'POST') {
      return await startRefresh();
    }
    if (req.method === 'GET') {
      return await refreshStatus();
    }
    return reply(405, {error: 'Use GET or POST'});
  } catch (error) {
    console.error('garmin-refresh failed', String(error));
    return reply(500, {error: 'Refresh failed'});
  }
});

// Start one refresh, at most once every 10 minutes.
async function startRefresh() {
  const result = await sql.begin(async (tx: any) => {
    // One button press at a time.
    await tx`select pg_advisory_xact_lock(hashtext(${WORKFLOW}))`;

    const last = await lastTrigger(tx);
    if (last !== null) {
      const ageMinutes = (Date.now() - last.getTime()) / 60000;
      const lastRun = await findRun(tx, last);
      const lastFailed = lastRun !== null && lastRun.phase === 'failed';
      const neverRan = lastRun === null && ageMinutes * 60 > NO_RUN_SECONDS;
      if (ageMinutes < WAIT_MINUTES && !lastFailed && !neverRan) {
        return {status: 'running', started_at: last.toISOString()};
      }
    }

    await tx`select public.admin_run_workflow(${WORKFLOW}, ${TRIGGERED_BY})`;

    const rows = await tx`
      insert into public.admin_workflow_triggers (workflow, triggered_by)
      values (${WORKFLOW}, ${TRIGGERED_BY})
      returning triggered_at`;
    return {status: 'started', started_at: rows[0].triggered_at.toISOString()};
  });
  return reply(200, result);
}

// Say where the latest refresh is: pulling, updating, done or failed.
async function refreshStatus() {
  const last = await lastTrigger(sql);
  if (last === null) {
    return reply(200, {phase: 'none'});
  }

  const run = await findRun(sql, last);
  if (run !== null) {
    return reply(200, {phase: run.phase, started_at: last.toISOString()});
  }

  // No run yet: still queued, unless GitHub never started one.
  const ageSeconds = (Date.now() - last.getTime()) / 1000;
  const phase = ageSeconds > NO_RUN_SECONDS ? 'failed' : 'pulling';
  return reply(200, {phase: phase, started_at: last.toISOString()});
}

async function lastTrigger(db: any): Promise<Date | null> {
  const rows = await db`
    select triggered_at from public.admin_workflow_triggers
    where workflow = ${WORKFLOW}
    order by triggered_at desc
    limit 1`;
  if (rows.length === 0) {
    return null;
  }
  return rows[0].triggered_at;
}

// The refresh run started at or after this trigger, and its phase.
async function findRun(db: any, since: Date): Promise<{phase: string} | null> {
  const token = await githubToken(db);
  const after = encodeURIComponent('>=' + new Date(since.getTime() - 5000).toISOString());

  const runs = await github(token, `/actions/workflows/${WORKFLOW}/runs?event=workflow_dispatch&per_page=1&created=${after}`);
  if (runs.workflow_runs.length === 0) {
    return null;
  }
  const run = runs.workflow_runs[0];

  if (run.status === 'completed') {
    const phase = run.conclusion === 'success' ? 'done' : 'failed';
    return {phase: phase};
  }

  // The pull job finishing means the page rebuild has started.
  const jobs = await github(token, `/actions/runs/${run.id}/jobs?per_page=20`);
  let pullDone = false;
  for (const job of jobs.jobs) {
    if (job.conclusion === 'failure' || job.conclusion === 'cancelled') {
      return {phase: 'failed'};
    }
    if (job.name.startsWith('pull') && job.status === 'completed') {
      pullDone = true;
    }
  }
  return {phase: pullDone ? 'updating' : 'pulling'};
}

// The GitHub token stays in Vault and on the server.
async function githubToken(db: any): Promise<string> {
  const rows = await db`
    select decrypted_secret from vault.decrypted_secrets
    where name = 'github_dispatch_token'`;
  return rows[0].decrypted_secret;
}

async function github(token: string, path: string): Promise<any> {
  const response = await fetch(`https://api.github.com/repos/${REPO}${path}`, {
    headers: {
      'Accept': 'application/vnd.github+json',
      'Authorization': `Bearer ${token}`,
      'User-Agent': 'project-adrian'
    }
  });
  if (!response.ok) {
    throw new Error(`GitHub ${response.status} on ${path.split('?')[0]}`);
  }
  return await response.json();
}

function reply(status: number, body: unknown) {
  const headers = {
    'Access-Control-Allow-Origin': PAGE_ORIGIN,
    'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
    'Access-Control-Allow-Headers': 'content-type',
    'Cache-Control': 'no-store',
    'Content-Type': 'application/json'
  };
  return new Response(body === null ? null : JSON.stringify(body), {status: status, headers: headers});
}
