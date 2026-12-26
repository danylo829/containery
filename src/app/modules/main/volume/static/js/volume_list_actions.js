initFilters([
    { selector: '#docker_host', paramName: 'docker_host', placeholder: 'Filter by docker host' }
]);

bindPruneAction('volume', 'Are you sure you want to delete all unused volumes?');

document.querySelectorAll('.create-volume-btn').forEach(btn => {
    btn.addEventListener('click', () => {
        const fields = [
            { name: 'name', label: 'Name', placeholder: 'e.g. app_data', required: true },
            { name: 'driver', label: 'Driver', defaultValue: 'local' },
        ];
        const hosts = getHostOptions();
        if (hosts.length > 1) {
            fields.push({ name: 'host_id', label: 'Docker host', type: 'select', options: hosts });
        }
        openFormModal({
            title: 'Create Volume',
            fields,
            submitLabel: 'Create',
            url: '/volume/api/create',
            returnUrl: '/volume/list',
        });
    });
});

initBulkSelection('/volume/api/bulk', 'volume');
