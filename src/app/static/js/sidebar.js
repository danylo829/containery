const menuToggle = document.getElementById('menu-toggle');
if (menuToggle) {
    menuToggle.addEventListener('click', function () {
        const sidebar = document.querySelector('.sidebar');
        const body = document.querySelector('body');
        if (!sidebar) return;
        sidebar.classList.toggle('closed');

        body.style.overflow = sidebar.classList.contains('closed') ? 'auto' : 'hidden';

        fetch('/toggle-sidebar', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': csrfToken
            }
        }).catch(() => {});
    });
}
