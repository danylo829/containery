const textarea = document.getElementById('log-textarea');
const logInput = document.getElementById('log-lines');
const logSearch = document.getElementById('log-search');
const logMatchCount = document.getElementById('log-match-count');
const followBtn = document.getElementById('log-follow-btn');
const wrapBtn = document.getElementById('log-wrap-btn');
const copyBtn = document.getElementById('log-copy-btn');
const downloadBtn = document.getElementById('log-download-btn');

attachFilter('#stream', 'stream', 'Filter by stream');

let fullLogText = textarea ? textarea.value : '';
let followTimer = null;

function applyLogFilter() {
    if (!textarea) return;
    const query = logSearch ? logSearch.value.trim().toLowerCase() : '';
    if (!query) {
        textarea.value = fullLogText;
        if (logMatchCount) logMatchCount.textContent = '';
        return;
    }

    const lines = fullLogText.split('\n');
    const matched = lines.filter(line => line.toLowerCase().includes(query));
    textarea.value = matched.join('\n');
    if (logMatchCount) {
        logMatchCount.textContent = `${matched.length} match${matched.length === 1 ? '' : 'es'}`;
    }
}

function isNearBottom(el) {
    return el.scrollHeight - el.scrollTop - el.clientHeight < 60;
}

function scrollToBottom() {
    if (textarea) {
        textarea.scrollTop = textarea.scrollHeight;
    }
}

async function pollLogs() {
    if (!textarea) return;
    const containerId = textarea.getAttribute('data-container-id');
    const stream = textarea.getAttribute('data-stream') || 'all';
    const tail = logInput ? (logInput.value.trim() || '100') : '100';
    if (!containerId) return;

    const shouldStick = isNearBottom(textarea);
    try {
        const resp = await fetch(
            `/container/api/${encodeURIComponent(containerId)}/logs?tail=${encodeURIComponent(tail)}&stream=${encodeURIComponent(stream)}`
        );
        if (!resp.ok) return;
        const data = await resp.json();
        if (typeof data.logs === 'string' && data.logs !== fullLogText) {
            fullLogText = data.logs;
            applyLogFilter();
            if (shouldStick) scrollToBottom();
        }
    } catch {
        // Ignore transient polling failures
    }
}

function stopFollowing() {
    if (followTimer) {
        clearInterval(followTimer);
        followTimer = null;
    }
    if (followBtn) followBtn.classList.remove('active');
}

function startFollowing() {
    stopFollowing();
    if (followBtn) followBtn.classList.add('active');
    pollLogs();
    followTimer = setInterval(pollLogs, 2000);
}

scrollToBottom();

if (logSearch) {
    logSearch.addEventListener('input', applyLogFilter);
}

if (logInput) {
    logInput.addEventListener('blur', () => {
        const value = logInput.value.trim();
        if (value) {
            const url = new URL(window.location.href);
            url.searchParams.set('tail', value);
            window.location.href = url.toString();
        }
    });

    logInput.addEventListener('keyup', e => {
        if (e.key === 'Enter') logInput.blur();
    });
}

if (followBtn) {
    followBtn.addEventListener('click', () => {
        if (followTimer) {
            stopFollowing();
        } else {
            startFollowing();
        }
    });
}

document.addEventListener('visibilitychange', () => {
    if (document.hidden && followTimer) {
        clearInterval(followTimer);
        followTimer = null;
    } else if (!document.hidden && followBtn && followBtn.classList.contains('active') && !followTimer) {
        pollLogs();
        followTimer = setInterval(pollLogs, 2000);
    }
});

if (wrapBtn && textarea) {
    wrapBtn.addEventListener('click', () => {
        const wrapped = textarea.classList.toggle('wrap-lines');
        wrapBtn.classList.toggle('active', wrapped);
    });
}

if (copyBtn && textarea) {
    copyBtn.addEventListener('click', async () => {
        try {
            await navigator.clipboard.writeText(textarea.value);
            if (typeof showFlashMessage === 'function') {
                showFlashMessage('Logs copied to clipboard.', 'success');
            }
        } catch {
            if (typeof showFlashMessage === 'function') {
                showFlashMessage('Failed to copy logs.', 'error');
            }
        }
    });
}

if (downloadBtn && textarea) {
    downloadBtn.addEventListener('click', () => {
        const name = (textarea.getAttribute('data-container-name') || 'container').replace(/[^a-zA-Z0-9._-]/g, '_');
        const blob = new Blob([textarea.value], { type: 'text/plain;charset=utf-8' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `${name}.log`;
        a.click();
        URL.revokeObjectURL(url);
    });
}
