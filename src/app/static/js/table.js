function updateUrlParams(params) {
    const url = new URL(window.location.href);
    for (const [key, value] of Object.entries(params)) {
        if (value === null || value === '') {
            url.searchParams.delete(key);
        } else {
            url.searchParams.set(key, value);
        }
    }
    window.location.href = url.toString();
}

function createEmptyRow() {
    const row = document.createElement('tr');
    row.id = 'no-rows-message';
    const cell = document.createElement('td');
    cell.colSpan = 100;
    cell.className = 'table-empty-cell';
    const text = document.createElement('p');
    text.textContent = 'No matching records found';
    cell.appendChild(text);
    row.appendChild(cell);
    return row;
}

function initServerSideTable(tableElement) {
    const urlParams = new URLSearchParams(window.location.search);
    const currentSortCol = urlParams.get('sort_col');
    const currentSortDir = urlParams.get('sort_dir');

    tableElement.querySelectorAll('th[data-sort]').forEach(th => {
        const sortKey = th.getAttribute('data-sort');
        if (sortKey === currentSortCol) {
            th.classList.add(currentSortDir === 'desc' ? 'descending' : 'ascending');
        }

        th.addEventListener('click', function() {
            const isAscending = th.classList.contains('ascending');
            updateUrlParams({
                sort_col: sortKey,
                sort_dir: isAscending ? 'desc' : 'asc',
                page: 1
            });
        });
    });

    const tbody = tableElement.querySelector('tbody');
    if (tbody && tbody.children.length === 0) {
        tbody.appendChild(createEmptyRow());
    }
}

function initClientSideTable(tableElement) {
    const headers = tableElement.querySelectorAll('th[data-sort]');
    headers.forEach(th => {
        th.addEventListener('click', function() {
            const tbody = tableElement.querySelector('tbody');
            if (!tbody) return;
            const rows = Array.from(tbody.querySelectorAll('tr:not(#no-rows-message)'));
            const index = Array.from(th.parentNode.children).indexOf(th);
            const isAscending = th.classList.contains('ascending');

            headers.forEach(otherTh => {
                otherTh.classList.remove('ascending', 'descending');
            });

            th.classList.add(isAscending ? 'descending' : 'ascending');
            const sortAscending = th.classList.contains('ascending');

            rows.sort((a, b) => {
                const cellA = a.children[index] ? a.children[index].textContent.trim() : '';
                const cellB = b.children[index] ? b.children[index].textContent.trim() : '';

                if (cellA !== '' && cellB !== '' && !isNaN(cellA) && !isNaN(cellB)) {
                    return sortAscending ? cellA - cellB : cellB - cellA;
                }
                return sortAscending ? cellA.localeCompare(cellB) : cellB.localeCompare(cellA);
            });

            rows.forEach(row => tbody.appendChild(row));
            const noRowsMessage = tbody.querySelector('#no-rows-message');
            if (noRowsMessage) {
                tbody.appendChild(noRowsMessage);
            }
        });
    });

    const searchField = document.getElementById('search');
    if (searchField) {
        searchField.addEventListener('input', function() {
            const searchValue = this.value.toLowerCase();
            const tbody = tableElement.querySelector('tbody');
            if (!tbody) return;
            const rows = tbody.querySelectorAll('tr:not(#no-rows-message)');
            let visibleRowCount = 0;

            rows.forEach(row => {
                const match = Array.from(row.cells).some(
                    cell => cell.textContent.toLowerCase().includes(searchValue)
                );
                row.style.display = match ? '' : 'none';
                if (match) visibleRowCount++;
            });

            let noRowsMessage = tbody.querySelector('#no-rows-message');
            if (visibleRowCount === 0) {
                if (!noRowsMessage) {
                    noRowsMessage = createEmptyRow();
                    tbody.appendChild(noRowsMessage);
                }
                noRowsMessage.style.display = '';
            } else if (noRowsMessage) {
                noRowsMessage.style.display = 'none';
            }
        });
    }
}

const serverSideTable = document.querySelector('table[data-total-pages]');
if (serverSideTable) {
    initServerSideTable(serverSideTable);

    const searchField = document.getElementById('search');
    const searchReset = document.getElementById('search-reset');

    if (searchField) {
        const currentSearch = new URLSearchParams(window.location.search).get('search');
        if (currentSearch) {
            searchField.value = currentSearch;
        }

        let searchTimeout = null;
        searchField.addEventListener('input', function() {
            const val = this.value;
            if (searchTimeout) clearTimeout(searchTimeout);
            searchTimeout = setTimeout(() => {
                updateUrlParams({ search: val, page: 1 });
            }, 500);
        });

        if (searchReset) {
            searchReset.addEventListener('click', function() {
                searchField.value = '';
                updateUrlParams({ search: '', page: 1 });
            });
        }
    }
} else {
    document.querySelectorAll('table').forEach(table => {
        initClientSideTable(table);
    });

    const searchField = document.getElementById('search');
    const searchReset = document.getElementById('search-reset');
    if (searchField && searchReset) {
        searchReset.addEventListener('click', function() {
            searchField.value = '';
            searchField.dispatchEvent(new Event('input'));
        });
    }
}
