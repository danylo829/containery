initFilters([
    { selector: '#compose', paramName: 'compose', placeholder: 'Filter by compose' },
    { selector: '#docker_host', paramName: 'docker_host', placeholder: 'Filter by docker host' }
]);

document.querySelectorAll('.prune-btn').forEach(button => {
    button.addEventListener('click', function() {
        const url = new URL(window.location);
        const hasComposeFilter = url.searchParams.has('compose');
        const hasDockerHostFilter = url.searchParams.has('docker_host');

        const message = hasDockerHostFilter
            ? 'Delete all stopped containers on selected hosts?'
            : 'Delete all stopped containers?';
        const secondaryText = hasComposeFilter ? 'Note: Compose filter is not applied.' : null;

        openModal('/container/api/prune' + url.search, 'POST', message, '/container/list', secondaryText);
    });
});

async function fetchNetworkOptions(hostId) {
    const base = [{ value: '', label: 'Default (bridge)' }];
    try {
        const query = hostId ? `?host_id=${encodeURIComponent(hostId)}` : '';
        const resp = await fetch(`/container/api/networks${query}`);
        if (!resp.ok) return base;
        const data = await resp.json();
        const extras = (data.networks || []).map(n => ({
            value: n.name,
            label: n.driver ? `${n.name} (${n.driver})` : n.name,
        }));
        return base.concat(extras);
    } catch {
        return base;
    }
}

document.querySelectorAll('.run-container-btn').forEach(btn => {
    btn.addEventListener('click', async () => {
        const hosts = getHostOptions();
        const initialHostId = hosts.length > 0 ? hosts[0].value : '';
        const networkOptions = await fetchNetworkOptions(initialHostId);

        const fields = [
            { name: 'image', label: 'Image', placeholder: 'e.g. nginx:alpine', required: true },
            { name: 'name', label: 'Name (optional)', placeholder: 'e.g. my-web' },
            { name: 'ports', label: 'Ports (optional)', placeholder: 'e.g. 8080:80, 8443:443' },
            { name: 'env', label: 'Env vars (optional)', placeholder: 'KEY=VALUE, FOO=BAR' },
            {
                name: 'network',
                label: 'Network',
                type: 'select',
                defaultValue: '',
                options: networkOptions,
            },
            {
                name: 'restart_policy',
                label: 'Restart policy',
                type: 'select',
                defaultValue: 'unless-stopped',
                options: [
                    { value: 'no', label: 'no' },
                    { value: 'unless-stopped', label: 'unless-stopped' },
                    { value: 'always', label: 'always' },
                    { value: 'on-failure', label: 'on-failure' },
                ],
            },
            { name: 'start', label: 'Start immediately', type: 'checkbox', defaultValue: true },
        ];
        if (hosts.length > 1) {
            fields.push({ name: 'host_id', label: 'Docker host', type: 'select', defaultValue: initialHostId, options: hosts });
        }

        openFormModal({
            title: 'Run Container',
            fields,
            submitLabel: 'Run',
            url: '/container/api/create',
            returnUrl: '/container/list',
        });

        const hostSelect = document.getElementById('modal-field-host_id');
        const netSelect = document.getElementById('modal-field-network');
        if (hostSelect && netSelect) {
            hostSelect.addEventListener('change', async () => {
                const updated = await fetchNetworkOptions(hostSelect.value);
                if (netSelect._slimSelect) {
                    netSelect._slimSelect.setData(updated.map(o => ({ text: o.label, value: o.value })));
                } else {
                    netSelect.innerHTML = '';
                    updated.forEach(o => {
                        const opt = document.createElement('option');
                        opt.value = o.value;
                        opt.textContent = o.label;
                        netSelect.appendChild(opt);
                    });
                }
            });
        }
    });
});

initBulkSelection('/container/api/bulk', 'container');
