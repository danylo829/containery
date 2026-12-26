let updateInterval;

function formatUptime(seconds) {
    if (!Number.isFinite(seconds) || seconds <= 0) return '-';
    const days = Math.floor(seconds / 86400);
    const hours = Math.floor((seconds % 86400) / 3600);
    const mins = Math.floor((seconds % 3600) / 60);
    if (days > 0) return `${days}d ${hours}h ${mins}m`;
    if (hours > 0) return `${hours}h ${mins}m`;
    return `${mins}m`;
}

function setProgressBar(selector, percent) {
    const bar = document.querySelector(selector);
    if (!bar) return;
    const clamped = Math.max(0, Math.min(100, Number(percent) || 0));
    bar.style.width = `${clamped}%`;
    bar.classList.remove('warn', 'crit');
    if (clamped >= 85) {
        bar.classList.add('crit');
    } else if (clamped >= 65) {
        bar.classList.add('warn');
    }
}

function updateUsage() {
    fetch('/dashboard/api/usage')
        .then(response => {
            if (!response.ok) return null;
            return response.json();
        })
        .then(data => {
            if (!data) return;

            setProgressBar('.cpu-usage .progress', data.cpu);
            const cpuText = document.querySelector('.cpu-usage .usage-text');
            if (cpuText) cpuText.textContent = `${data.cpu}%`;

            setProgressBar('.ram-usage .progress', data.ram_percent);
            const ramText = document.querySelector('.ram-usage .usage-text');
            if (ramText) ramText.textContent = `${data.ram_absolute} / ${data.ram_total} GB (${data.ram_percent}%)`;

            setProgressBar('.disk-usage .progress', data.disk_percent);
            const diskText = document.querySelector('.disk-usage .usage-text');
            if (diskText) diskText.textContent = `${data.disk_used_gb} / ${data.disk_total_gb} GB (${data.disk_percent}%)`;

            const uptimeEl = document.getElementById('host-uptime');
            if (uptimeEl) uptimeEl.textContent = `Up ${formatUptime(data.uptime_seconds)}`;

            const loadCells = document.querySelectorAll('.load-average td');
            if (loadCells.length >= 3 && Array.isArray(data.load_average)) {
                loadCells[0].textContent = data.load_average[0].toFixed(2);
                loadCells[1].textContent = data.load_average[1].toFixed(2);
                loadCells[2].textContent = data.load_average[2].toFixed(2);
            }
        })
        .catch(error => console.error('Error fetching usage data:', error));
}

function stopUpdating() {
    if (updateInterval) {
        clearInterval(updateInterval);
        updateInterval = null;
    }
}

function startUpdating() {
    stopUpdating();
    const safeSeconds = Math.max(1, Number(intervalSeconds) || 5);
    updateInterval = setInterval(updateUsage, safeSeconds * 1000);
    updateUsage();
}

document.addEventListener('visibilitychange', function() {
    if (document.hidden) {
        stopUpdating();
    } else {
        startUpdating();
    }
});

const closeBtn = document.querySelector('.update-notification .close-btn');
const notification = document.querySelector('.update-notification');
if (closeBtn && notification) {
    closeBtn.addEventListener('click', function() {
        notification.classList.add('hidden');
        fetch('/dashboard/api/dismiss-update-notification', {
            method: 'POST',
            headers: {
                'X-CSRFToken': csrfToken,
                'Content-Type': 'application/json',
            }
        }).catch(() => {});
    });
}

startUpdating();
