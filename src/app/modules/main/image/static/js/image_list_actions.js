initFilters([
    { selector: '#docker_host', paramName: 'docker_host', placeholder: 'Filter by docker host' }
]);

bindPruneAction('image', 'Are you sure you want to delete all unused images?');
