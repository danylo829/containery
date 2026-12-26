let updateInterval;

function updateUsage() {
    fetch('/dashboard/api/usage')
        .then(response => {
            if (!response.ok) return null;
            return response.json();
        })
        .then(data => {
            if (!data) return;
            document.querySelector('.cpu-usage .progress').style.width = data.cpu + '%';
            document.querySelector('.cpu-usage .usage-text').innerText = `${data.cpu}%`;

            document.querySelector('.ram-usage .progress').style.width = data.ram_percent + '%';
            document.querySelector('.ram-usage .usage-text').innerText = `${data.ram_absolute} GB / ${data.ram_total} GB`;

            const loadAverageCells = document.querySelectorAll('.load-average td');
            loadAverageCells[0].innerText = data.load_average[0].toFixed(2);
            loadAverageCells[1].innerText = data.load_average[1].toFixed(2);
            loadAverageCells[2].innerText = data.load_average[2].toFixed(2);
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
        notification.style.display = 'none';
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
