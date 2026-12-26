const $ = id => document.getElementById(id);
const POLL_MS = 100;
const LABELS = { idle: 'Standing by', listening: 'Listening', recognizing: 'Thinking', speaking: 'Speaking' };

/* ── Reactor: the outer ring is a recording of the conversation ───────── */
const TICKS = 200;  // 20 seconds, one tick per poll
const history = Array.from({ length: TICKS }, () => ({ you: 0, jarvis: 0 }));
const canvas = $('reactor');
const ctx = canvas.getContext('2d');
const calm = matchMedia('(prefers-reduced-motion: reduce)');
let glow = 0;
let status = 'offline';

function draw(now) {
    const size = canvas.clientWidth * devicePixelRatio;
    if (canvas.width !== size) canvas.width = canvas.height = size;
    const R = size / 2;
    ctx.setTransform(1, 0, 0, 1, R, R);
    ctx.clearRect(-R, -R, size, size);

    const latest = history[TICKS - 1];
    const breath = calm.matches ? 0 : Math.sin(now / 1100) * 0.04;
    const target = status === 'offline' ? 0.05 : 0.42 + breath + latest.jarvis * 0.9;
    glow += (target - glow) * 0.14;

    // Newest sound is at the top; older sound moves clockwise and fades
    ctx.lineCap = 'round';
    ctx.lineWidth = R * 0.011;
    history.forEach(({ you, jarvis }, i) => {
        const age = TICKS - 1 - i;
        ctx.save();
        ctx.rotate(age / TICKS * Math.PI * 2);
        ctx.globalAlpha = 1 - age / TICKS * 0.8;
        ctx.strokeStyle = jarvis > you ? '#e4f7ff' : '#f3b74a';
        ctx.beginPath();
        ctx.moveTo(0, -R * (0.79 + you * 0.19));
        ctx.lineTo(0, -R * (0.785 - jarvis * 0.15));
        ctx.stroke();
        ctx.restore();
    });

    // Arc light, brightening with Jarvis's voice
    const halo = ctx.createRadialGradient(0, 0, R * 0.1, 0, 0, R * (0.5 + glow * 0.3));
    halo.addColorStop(0, `rgba(228, 247, 255, ${Math.min(glow * 1.1, 0.95)})`);
    halo.addColorStop(0.45, `rgba(160, 222, 255, ${Math.min(glow * 0.5, 0.6)})`);
    halo.addColorStop(1, 'rgba(160, 222, 255, 0)');
    ctx.globalCompositeOperation = 'lighter';  // adds light, where normal blending turns red to grey
    ctx.fillStyle = halo;
    ctx.beginPath();
    ctx.arc(0, 0, R * 0.8, 0, Math.PI * 2);
    ctx.fill();
    ctx.globalCompositeOperation = 'source-over';

    // Ten coils, like the chest piece
    for (let i = 0; i < 10; i++) {
        ctx.save();
        ctx.rotate((i + 0.5) * Math.PI / 5);
        ctx.beginPath();
        ctx.arc(0, 0, R * 0.57, -0.235, 0.235);
        ctx.arc(0, 0, R * 0.44, 0.2, -0.2, true);
        ctx.closePath();
        ctx.fillStyle = '#f3b74a';
        ctx.globalAlpha = 0.5 + Math.min(glow, 1) * 0.5;
        ctx.fill();
        ctx.globalAlpha = 1;
        ctx.strokeStyle = '#4a070d';
        ctx.lineWidth = R * 0.01;
        for (const r of [0.475, 0.505, 0.535]) {
            ctx.beginPath();
            ctx.arc(0, 0, R * r, -0.21, 0.21);
            ctx.stroke();
        }
        ctx.restore();
    }

    ctx.beginPath();
    ctx.arc(0, 0, R * 0.36, 0, Math.PI * 2);
    ctx.strokeStyle = '#f3b74a';
    ctx.lineWidth = R * 0.018;
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(0, 0, R * (0.2 + Math.min(glow, 1.2) * 0.06), 0, Math.PI * 2);
    ctx.fillStyle = `rgba(255, 255, 255, ${Math.min(0.2 + glow, 1)})`;
    ctx.fill();

    requestAnimationFrame(draw);
}

/* ── State ────────────────────────────────────────────────────────────── */
function show(state) {
    status = state.status;
    document.body.dataset.status = status;
    // Setting only on change keeps screen readers from repeating themselves
    const set = (id, text) => { if ($(id).textContent !== text) $(id).textContent = text; };
    set('status', LABELS[status] || 'Not connected');

    if (state.stats) {
        set('said', state.said || '');
        const reply = state.text || (state.said ? '' : 'Say something to Jarvis.');
        set('reply', reply);
        $('reply').className = reply.length > 260 ? 'longer' : reply.length > 90 ? 'long' : '';
        for (const id of ['cpu', 'ram', 'battery']) set(id, state.stats[id] || '–');
    }

    const hint = status === 'offline' ? "Jarvis isn't running. Start main.py and this page will reconnect."
        : state.mic_silent ? 'Your microphone is silent. Check that it isn\'t muted in Windows sound settings.' : '';
    set('hint', hint);
    $('hint').hidden = !hint;

    // Speech is quiet on a linear scale, so lift the low end
    const { you = 0, jarvis = 0 } = state.levels || {};
    history.shift();
    history.push({ you: Math.sqrt(you), jarvis: Math.sqrt(jarvis) });
}

async function poll() {
    try {
        show(await (await fetch('/state')).json());
    } catch {
        show({ status: 'offline' });
    }
    setTimeout(poll, POLL_MS);
}

function tick() {
    const now = new Date();
    $('date').textContent = now.toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' });
    $('time').textContent = now.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' });
}

$('command').addEventListener('submit', async event => {
    event.preventDefault();
    const input = $('command-input');
    const command = input.value.trim();
    if (!command) return;
    try {
        await fetch('/input', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ command })
        });
        input.value = '';
    } catch {
        // The text stays in the box, and the poll shows that Jarvis is offline
    }
});

tick();
setInterval(tick, 1000);
poll();
requestAnimationFrame(draw);
