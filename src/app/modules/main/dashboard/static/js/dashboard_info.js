document.querySelectorAll('.prune-btn').forEach(button => {
    button.addEventListener('click', function() {
        const url = '/dashboard/api/prune';
        const method = 'POST';
        const message = 'Are you sure you want to delete all unused data and build cache? This cannot be undone.';
        const returnUrl = '/dashboard/info';

        openModal(url, method, message, returnUrl);
    });
});
