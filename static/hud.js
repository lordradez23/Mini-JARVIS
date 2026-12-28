const $ = id => document.getElementById(id);
const LABELS = { idle: 'Standing by', listening: 'Listening', recognizing: 'Thinking', speaking: 'Speaking' };

/* ── Orb: a still circle that bends out of shape with Jarvis's voice ──── */
const canvas = $('orb');
const ctx = canvas.getContext('2d');
const calm = matchMedia('(prefers-reduced-motion: reduce)');
let status = 'offline';
let live = false;  // basic mode cannot be cut off
let level = 0;   // latest loudness of Jarvis's voice
let voice = 0;   // the same, smoothed
let phase = 0;

function outline(radius, bend, turn) {
    ctx.beginPath();
    for (let i = 0; i <= 180; i++) {
        const a = i / 90 * Math.PI;
        const wave = Math.sin(2 * a + turn) * 0.4 + Math.sin(3 * a - turn * 1.4) * 0.4 + Math.sin(5 * a + turn * 0.8) * 0.2;
        const r = radius * (1 + bend * wave);
        ctx.lineTo(Math.cos(a) * r, Math.sin(a) * r);
    }
    ctx.closePath();
}

function draw() {
    const size = Math.round(canvas.clientWidth * devicePixelRatio);
    if (canvas.width !== size) canvas.width = canvas.height = size;
    const R = size / 2;
    ctx.setTransform(1, 0, 0, 1, R, R);
    ctx.clearRect(-R, -R, size, size);

    voice += (level - voice) * 0.15;
    phase += 0.012 + voice * 0.05;
    const bend = calm.matches ? 0 : voice * 0.5;
    ctx.globalAlpha = status === 'offline' ? 0.3 : 1;

    const glow = ctx.createRadialGradient(0, 0, R * 0.2, 0, 0, R * (0.5 + voice * 0.3));
    glow.addColorStop(0, `rgba(47, 143, 224, ${0.35 + voice * 0.4})`);
    glow.addColorStop(1, 'rgba(47, 143, 224, 0)');
    ctx.fillStyle = glow;
    ctx.fillRect(-R, -R, size, size);

    outline(R * 0.34, bend * 1.25, phase + 0.9);
    ctx.strokeStyle = 'rgba(94, 178, 255, 0.55)';
    ctx.lineWidth = R * 0.006;
    ctx.stroke();

    outline(R * 0.28, bend, phase);
    ctx.fillStyle = '#0d1020';
    ctx.fill();
    ctx.strokeStyle = '#eaf4ff';
    ctx.lineWidth = R * 0.018;
    ctx.stroke();

    requestAnimationFrame(draw);
}

/* ── State ────────────────────────────────────────────────────────────── */
function show(state) {
    status = state.status;
    live = Boolean(state.levels);
    // Quiet speech is lifted so that it still moves the ring. Basic mode sends no levels.
    level = status !== 'speaking' ? 0 : state.levels ? Math.sqrt(state.levels.jarvis) : 0.5;

    // Setting only on change keeps screen readers from repeating themselves
    const set = (id, text) => { if ($(id).textContent !== text) $(id).textContent = text; };
    set('status', LABELS[status] || 'Not connected');
    if (status === 'listening') set('reply', state.text || '');
    set('hint', status === 'offline' ? "Jarvis isn't running. Start main.py and this page will reconnect."
        : state.mic_silent ? "Your microphone is silent. Check that it isn't muted in Windows sound settings." : '');
}

async function poll() {
    try {
        show(await (await fetch('/state')).json());
    } catch {
        show({ status: 'offline' });
    }
    setTimeout(poll, 80);
}

/* ── Typing: any key opens the box, Escape or sending closes it, and Escape silences Jarvis ───────── */
const input = $('command-input');
const send = command => fetch('/input', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ command })
});

document.addEventListener('keydown', event => {
    if (event.key === 'Escape') {
        input.blur();
        if (live && status === 'speaking') send('be quiet').catch(() => {});  // offline shows on the page
    }
    else if (event.key.length === 1 && !event.ctrlKey && !event.metaKey && !event.altKey) input.focus();
});

$('command').addEventListener('submit', async event => {
    event.preventDefault();
    const command = input.value.trim();
    if (!command) return;
    try {
        await send(command);
        input.value = '';
        input.blur();
    } catch {
        // The text stays in the box, and the poll shows that Jarvis is offline
    }
});

poll();
draw();
