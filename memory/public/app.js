const $ = id => document.getElementById(id);
const STORED = 'jarvis-memory-key';

// A sign-in link carries the key after #, which browsers never send to the server
if (location.hash.startsWith('#key=')) {
    localStorage.setItem(STORED, decodeURIComponent(location.hash.slice(5)));
    history.replaceState(null, '', location.pathname);
}

let messageTimer;
function say(text) {
    $('message').textContent = text;
    clearTimeout(messageTimer);
    messageTimer = setTimeout(() => { $('message').textContent = ''; }, 5000);
}

function signIn(problem) {
    localStorage.removeItem(STORED);
    $('app').hidden = true;
    $('sign-in').hidden = false;
    if (problem) say(problem);
}

async function api(method, params) {
    const response = await fetch(`/api/memory?${new URLSearchParams(params)}`, {
        method, headers: { Authorization: `Bearer ${localStorage.getItem(STORED)}` },
    });
    const data = await response.json();
    if (response.status === 401) signIn('That key does not match.');
    if (!response.ok) throw new Error(data.error);
    return data;
}

function element(tag, text, className = '') {
    const node = document.createElement(tag);
    node.textContent = text;
    node.className = className;
    return node;
}

function deleteButton(node, kind, id, what) {
    const button = element('button', 'Delete', 'delete');
    button.type = 'button';
    button.setAttribute('aria-label', `Delete: ${what}`);
    button.onclick = async () => {
        if (!confirm(`Delete this permanently?\n\n${what}`)) return;
        try {
            await api('DELETE', { [kind]: id });
            node.remove();
            say('Deleted.');
        } catch (error) { say(error.message); }
    };
    return button;
}

let oldest;
let lastDay;

function addTurns(turns, searching) {
    for (const turn of turns) {
        const at = new Date(turn.at);
        const day = at.toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
        if (day !== lastDay) $('turns').append(element('h3', day));
        lastDay = day;
        const node = document.createElement('article');
        if (turn.said) node.append(element('p', turn.said, 'said'));
        if (turn.reply) node.append(element('p', turn.reply));
        node.append(element('time', at.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })));
        node.append(deleteButton(node, 'turn', turn.id, turn.said || turn.reply));
        $('turns').append(node);
    }
    oldest = turns.at(-1)?.id;
    $('more').hidden = searching || turns.length < 50;
}

let request = 0;
async function load() {
    const q = $('search').value.trim();
    const mine = ++request;
    try {
        const { memories, turns } = await api('GET', q ? { q } : {});
        if (mine !== request) return;  // a newer search is on its way
        $('sign-in').hidden = true;
        $('app').hidden = false;
        $('facts').replaceChildren(...memories.map(({ id, fact }) => {
            const item = element('li', '');
            item.append(element('span', fact), deleteButton(item, 'memory', id, fact));
            return item;
        }));
        if (!memories.length) $('facts').append(element('li', 'Nothing yet. Say "Jarvis, remember that…"'));
        $('turns').replaceChildren();
        lastDay = undefined;
        addTurns(turns, Boolean(q));
        if (!turns.length) $('turns').append(element('p', q ? 'No conversation matches that.' : 'Nothing yet. Talk to Jarvis and it will appear here.'));
    } catch (error) { say(error.message); }
}

$('sign-in').onsubmit = event => {
    event.preventDefault();
    localStorage.setItem(STORED, $('key').value.trim());
    $('key').value = '';
    load();
};
$('more').onclick = async () => {
    try { addTurns((await api('GET', { before: oldest })).turns, false); } catch (error) { say(error.message); }
};
let typing;
$('search').oninput = () => { clearTimeout(typing); typing = setTimeout(load, 300); };
$('share').onclick = async () => {
    await navigator.clipboard.writeText(`${location.origin}/#key=${encodeURIComponent(localStorage.getItem(STORED))}`);
    say('Copied. Anyone with this link can read your conversations.');
};
$('sign-out').onclick = () => signIn();

if (localStorage.getItem(STORED)) load(); else signIn();
