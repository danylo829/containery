initFilters([
    { selector: '#docker_host', paramName: 'docker_host', placeholder: 'Filter by docker host' }
]);

bindPruneAction('network', 'Are you sure you want to delete all unused networks?');

document.querySelectorAll('.create-network-btn').forEach(btn => {
    btn.addEventListener('click', () => {
        const fields = [
            { name: 'name', label: 'Name', placeholder: 'e.g. app_net', required: true },
            {
                name: 'driver',
                label: 'Driver',
                type: 'select',
                defaultValue: 'bridge',
                options: [
                    { value: 'bridge', label: 'bridge' },
                    { value: 'host', label: 'host' },
                    { value: 'none', label: 'none' },
                    { value: 'overlay', label: 'overlay' },
                ],
            },
            { name: 'internal', label: 'Internal network', type: 'checkbox', defaultValue: false },
        ];
        const hosts = getHostOptions();
        if (hosts.length > 1) {
            fields.push({ name: 'host_id', label: 'Docker host', type: 'select', options: hosts });
        }
        openFormModal({
            title: 'Create Network',
            fields,
            submitLabel: 'Create',
            url: '/network/api/create',
            returnUrl: '/network/list',
        });
    });
});

initBulkSelection('/network/api/bulk', 'network');
