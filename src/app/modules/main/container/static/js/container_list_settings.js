let modalOpened = false;

document.querySelectorAll('.settings-btn').forEach(button => {
    button.addEventListener('click', function() {
        openDraggableListModal();
    });
});

async function openDraggableListModal() {
    if (modalOpened) return;
    modalOpened = true;

    const disable_on_load = document.querySelector('.disable-on-load');
    showSpinner();
    if (disable_on_load) {
        disable_on_load.classList.add('disabled');
    }

    let response;
    try {
        response = await fetch('/container/list/settings');
    } catch (error) {
        modalOpened = false;
        handleError(error);
        return;
    }

    if (!response || !response.ok) {
        modalOpened = false;
        handleError(new Error('Failed to fetch modal content'));
        return;
    }

    const html = await response.text();
    const doc = new DOMParser().parseFromString(html, 'text/html');
    const modalContent = doc.querySelector('#containerListSettingsModal');
    if (!modalContent) {
        modalOpened = false;
        handleError(new Error('Invalid modal content'));
        return;
    }
    document.body.appendChild(modalContent);

    const draggableList = modalContent.querySelector('.draggable-list');
    enableHorizontalDrag(draggableList);

    const saveBtn = modalContent.querySelector('.btn.confirm');
    saveBtn.addEventListener('click', () => {
        const columns = Array.from(draggableList.querySelectorAll('.item')).map(item => ({
            name: item.querySelector('span').textContent,
            enabled: item.querySelector('input').checked
        }));
        const quick_actions = Array.from(modalContent.querySelectorAll('.quick-action-item input')).map(input => ({
            name: input.dataset.action,
            enabled: input.checked,
            url: input.dataset.url === 'true'
        }));

        fetch('/container/list/settings', {
            method: 'POST',
            headers: {
                'X-CSRFToken': csrfToken,
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({ columns, quick_actions })
        })
        .then(res => handleResponse(res))
        .catch(error => handleError(error));
    });

    const cancelBtn = modalContent.querySelector('.btn.cancel');
    cancelBtn.addEventListener('click', closeDraggableListModal);
    modalContent.addEventListener('click', function (event) {
        if (event.target === modalContent) closeDraggableListModal();
    });

    hideSpinner();
    if (disable_on_load) {
        disable_on_load.classList.remove('disabled');
    }
}

function closeDraggableListModal() {
    const modal = document.getElementById('containerListSettingsModal');
    if (modal) {
        modal.classList.add('closing');
        modal.addEventListener('animationend', () => {
            modal.remove();
            modalOpened = false;
        }, { once: true });
    }
}

function enableHorizontalDrag(container) {
    if (!container || typeof Sortable === 'undefined') return;
    Sortable.create(container, {
        animation: 150,
        direction: 'horizontal',
        draggable: '.item',
        filter: 'input, label',
        preventOnFilter: false,
        ghostClass: 'sortable-ghost',
        chosenClass: 'sortable-chosen',
        dragClass: 'sortable-drag'
    });
}

document.addEventListener('keydown', e => {
    const target = e.target;
    const isTyping = target && (
        target.tagName === 'INPUT' ||
        target.tagName === 'TEXTAREA' ||
        target.tagName === 'SELECT' ||
        target.isContentEditable
    );

    if (e.key === 'm' && !isTyping && !modalOpened && document.querySelector('.settings-btn')) {
        openDraggableListModal();
    } else if (e.key === 'Escape' && modalOpened) {
        closeDraggableListModal();
    }
});
