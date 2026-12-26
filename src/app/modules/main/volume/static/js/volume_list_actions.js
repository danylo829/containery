initFilters([
    { selector: '#docker_host', paramName: 'docker_host', placeholder: 'Filter by docker host' }
]);

bindPruneAction('volume', 'Are you sure you want to delete all unused volumes?');
