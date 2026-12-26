const modal = document.getElementById('terminal-settings-modal');
const form = document.getElementById('start-form');
const terminalWrapper = document.getElementById('terminal-wrapper');
const container = document.getElementById('terminal-container');
const commandSelect = document.getElementById('command-select');
const commandInput = document.getElementById('command-input');
const submitBtn = document.getElementById('submit-btn');

const computedStyle = getComputedStyle(document.body);
const terminalBg = computedStyle.getPropertyValue('--terminal-bg').trim() || '#000000';
const terminalFg = computedStyle.getPropertyValue('--terminal-fg').trim() || '#ffffff';

const xterm = new Terminal({
    theme: {
        background: terminalBg,
        foreground: terminalFg,
        cursor: terminalFg
    }
});
const fitAddon = new FitAddon.FitAddon();

const slim = new SlimSelect({
    select: '#command-select',
    settings: {
        showSearch: false,
    }
});

const charWidth = 9 + 0.2;
const charHeight = 17;

let socket;
let execId;

if (modal) {
    modal.classList.remove('hidden');
    modal.style.display = 'flex';
}

function getContainerSize() {
    const { width, height } = container.getBoundingClientRect();
    return {
        cols: Math.max(1, Math.floor(width / charWidth)),
        rows: Math.max(1, Math.floor(height / charHeight)),
    };
}

let resizeTimeout = null;
let observerInitialized = false;
function handleResize() {
    if (!execId || !socket) return;
    fitAddon.fit();
    socket.emit('resize_session', { cols: xterm.cols, rows: xterm.rows });
}

const resizeTerminalObserver = new ResizeObserver(() => {
    if (!observerInitialized) {
        observerInitialized = true;
        return;
    }
    if (resizeTimeout) clearTimeout(resizeTimeout);
    resizeTimeout = setTimeout(handleResize, 100);
});

commandInput.addEventListener('input', function () {
    if (commandInput.value.length > 0) {
        slim.disable();
    } else {
        slim.enable();
    }
});

window.addEventListener('beforeunload', () => {
    if (socket) {
        socket.disconnect();
    }
});

form.addEventListener('submit', (event) => {
    event.preventDefault();

    const user = document.getElementById('user-field').value;
    const containerId = submitBtn.getAttribute('data-container-id');
    const command = commandInput.value.length > 0 ? commandInput.value : commandSelect.value;
    const interactive = document.getElementById('interactive-flag').checked;
    const tty = document.getElementById('tty-flag').checked;

    if (modal) {
        modal.style.display = 'none';
        modal.classList.add('hidden');
    }

    form.style.display = 'none';
    terminalWrapper.classList.remove('hidden');
    terminalWrapper.style.display = 'block';

    xterm.loadAddon(fitAddon);
    xterm.open(container);
    fitAddon.fit();
    resizeTerminalObserver.observe(container);

    socket = io();
    const { cols, rows } = getContainerSize();

    socket.emit('start_session', {
        container_id: containerId,
        user: user,
        command: command,
        interactive: interactive,
        tty: tty,
        consoleSize: [rows, cols]
    });

    xterm.resize(cols, rows);

    xterm.onData(e => {
        socket.emit('input', { command: e });
    });

    socket.on('output', function(data) {
        xterm.write(data.data);
    });

    socket.on('exec_id', function(data) {
        execId = data.execId;
    });

    socket.on('connect_error', () => {
        xterm.write('\r\n\x1b[31mFailed to connect to terminal server.\x1b[0m\r\n');
    });

    socket.on('disconnect', () => {
        xterm.write('\r\n\x1b[31mConnection lost.\x1b[0m\r\n');
    });
});
