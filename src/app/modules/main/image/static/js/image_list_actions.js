initFilters([
    { selector: '#docker_host', paramName: 'docker_host', placeholder: 'Filter by docker host' }
]);

bindPruneAction('image', 'Are you sure you want to delete all unused images?');

document.querySelectorAll('.pull-image-btn').forEach(btn => {
    btn.addEventListener('click', () => {
        const fields = [
            { name: 'image', label: 'Image', placeholder: 'e.g. nginx:alpine', required: true },
        ];
        const hosts = getHostOptions();
        if (hosts.length > 1) {
            fields.push({ name: 'host_id', label: 'Docker host', type: 'select', options: hosts });
        }
        openFormModal({
            title: 'Pull Image',
            fields,
            submitLabel: 'Pull',
            url: '/image/api/pull',
            returnUrl: '/image/list',
        });
    });
});

initBulkSelection('/image/api/bulk', 'image');
