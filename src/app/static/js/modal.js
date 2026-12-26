let _activeModalSlimSelects = [];

function _destroyModalSelects() {
    _activeModalSlimSelects.forEach(ss => {
        try { ss.destroy(); } catch {}
    });
    _activeModalSlimSelects = [];
}

function _mountModal(modal) {
    _destroyModalSelects();
    const existing = document.getElementById('confirmationModal');
    if (existing) existing.remove();
    modal.addEventListener('click', function (event) {
        if (event.target === modal) closeModal();
    });
    document.body.appendChild(modal);
}

function createModal() {
    const modal = document.createElement('div');
    modal.id = 'confirmationModal';
    modal.className = 'modal';

    const modalContent = document.createElement('div');
    modalContent.className = 'modal-content';

    const header = document.createElement('h2');
    header.textContent = 'Confirmation';
    header.className = 'modal-header-center';

    const question = document.createElement('p');
    question.id = 'modalQuestion';
    question.textContent = 'Are you sure you want to perform this action?';

    const secondaryText = document.createElement('p');
    secondaryText.id = 'modalSecondaryText';
    secondaryText.className = 'modal-secondary-text';

    const buttonGroup = document.createElement('div');
    buttonGroup.className = 'button-group';

    const cancelBtn = document.createElement('button');
    cancelBtn.id = 'cancelBtn';
    cancelBtn.className = 'btn cancel';
    cancelBtn.textContent = 'Cancel';

    const confirmBtn = document.createElement('button');
    confirmBtn.id = 'confirmBtn';
    confirmBtn.className = 'btn delete';
    confirmBtn.textContent = 'Confirm';

    modalContent.appendChild(header);
    modalContent.appendChild(question);
    modalContent.appendChild(secondaryText);

    buttonGroup.appendChild(cancelBtn);
    buttonGroup.appendChild(confirmBtn);
    modalContent.appendChild(buttonGroup);

    modal.appendChild(modalContent);
    return modal;
}

function closeModal() {
    _destroyModalSelects();
    const modal = document.getElementById('confirmationModal');
    if (modal) {
        modal.classList.add('closing');
        const remove = () => {
            if (modal.parentNode) modal.remove();
        };
        modal.addEventListener('animationend', remove, { once: true });
        setTimeout(remove, 350);
    }
}

function openModal(url, method, question, returnUrl, secondaryText = null) {
    const confirmationModal = createModal();
    const confirmBtn = confirmationModal.querySelector('#confirmBtn');
    const cancelBtn = confirmationModal.querySelector('#cancelBtn');
    const modalQuestion = confirmationModal.querySelector('#modalQuestion');
    const modalSecondaryText = confirmationModal.querySelector('#modalSecondaryText');

    modalQuestion.textContent = question;

    if (secondaryText) {
        modalSecondaryText.textContent = secondaryText;
        modalSecondaryText.classList.remove('hidden');
    } else {
        modalSecondaryText.classList.add('hidden');
    }

    confirmBtn.addEventListener('click', function () {
        showSpinner();
        disableAllActions();
        closeModal();

        fetch(url, {
            method: method,
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': csrfToken
            },
        })
        .then(response => handleResponse(response, returnUrl))
        .catch(error => handleError(error));
    });

    cancelBtn.addEventListener('click', closeModal);
    _mountModal(confirmationModal);
}

function openFormModal({ title, fields, submitLabel = 'Create', url, returnUrl = null }) {
    const modal = document.createElement('div');
    modal.id = 'confirmationModal';
    modal.className = 'modal';

    const content = document.createElement('div');
    content.className = 'modal-content form-modal-content';

    const header = document.createElement('h2');
    header.textContent = title;
    header.className = 'modal-header-center';
    content.appendChild(header);

    const form = document.createElement('form');
    form.className = 'modal-form';

    const selectElements = [];

    fields.forEach(field => {
        const group = document.createElement('div');
        group.className = 'form-group';

        if (field.type === 'checkbox') {
            group.classList.add('form-group-inline');
            const textLabel = document.createElement('span');
            textLabel.className = 'toggle-label';
            textLabel.textContent = field.label;

            const input = document.createElement('input');
            input.type = 'checkbox';
            input.id = `modal-field-${field.name}`;
            input.name = field.name;
            input.checked = Boolean(field.defaultValue);

            const switchLabel = document.createElement('label');
            switchLabel.htmlFor = input.id;

            group.appendChild(textLabel);
            group.appendChild(input);
            group.appendChild(switchLabel);
        } else if (field.type === 'select') {
            const label = document.createElement('label');
            label.textContent = field.label;
            label.htmlFor = `modal-field-${field.name}`;
            group.appendChild(label);

            const select = document.createElement('select');
            select.id = `modal-field-${field.name}`;
            select.name = field.name;
            select.className = 'modal-select';
            (field.options || []).forEach(opt => {
                const option = document.createElement('option');
                option.value = opt.value;
                option.textContent = opt.label;
                if (String(opt.value) === String(field.defaultValue || '')) {
                    option.selected = true;
                }
                select.appendChild(option);
            });
            group.appendChild(select);
            selectElements.push(select);
        } else {
            const label = document.createElement('label');
            label.textContent = field.label;
            label.htmlFor = `modal-field-${field.name}`;
            group.appendChild(label);

            const input = document.createElement('input');
            input.type = field.type || 'text';
            input.id = `modal-field-${field.name}`;
            input.name = field.name;
            input.placeholder = field.placeholder || '';
            input.value = field.defaultValue || '';
            input.required = Boolean(field.required);
            group.appendChild(input);
        }

        form.appendChild(group);
    });

    const buttons = document.createElement('div');
    buttons.className = 'button-group';

    const cancelBtn = document.createElement('button');
    cancelBtn.type = 'button';
    cancelBtn.className = 'btn cancel';
    cancelBtn.textContent = 'Cancel';
    cancelBtn.addEventListener('click', closeModal);

    const submitBtn = document.createElement('button');
    submitBtn.type = 'submit';
    submitBtn.className = 'btn confirm';
    submitBtn.textContent = submitLabel;

    buttons.appendChild(cancelBtn);
    buttons.appendChild(submitBtn);
    form.appendChild(buttons);

    form.addEventListener('submit', e => {
        e.preventDefault();
        const payload = {};
        fields.forEach(field => {
            const el = form.elements[field.name];
            if (!el) return;
            payload[field.name] = field.type === 'checkbox' ? el.checked : el.value.trim();
        });

        showSpinner();
        disableAllActions();
        closeModal();

        fetch(url, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': csrfToken,
            },
            body: JSON.stringify(payload),
        })
        .then(response => handleResponse(response, returnUrl))
        .catch(error => handleError(error));
    });

    content.appendChild(form);
    modal.appendChild(content);
    _mountModal(modal);

    if (typeof SlimSelect !== 'undefined') {
        selectElements.forEach(select => {
            const ss = new SlimSelect({
                select,
                settings: {
                    showSearch: false,
                },
            });
            select._slimSelect = ss;
            _activeModalSlimSelects.push(ss);
        });
    }

    const firstInput = form.querySelector('input[type="text"]');
    if (firstInput) firstInput.focus();
}

function openJsonModal(title, data) {
    const modal = document.createElement('div');
    modal.id = 'confirmationModal';
    modal.className = 'modal';

    const content = document.createElement('div');
    content.className = 'modal-content json-modal-content';

    const header = document.createElement('h2');
    header.textContent = title;
    content.appendChild(header);

    const pre = document.createElement('pre');
    pre.className = 'json-viewer';
    const text = JSON.stringify(data, null, 2);
    pre.textContent = text;
    content.appendChild(pre);

    const buttons = document.createElement('div');
    buttons.className = 'button-group';

    const copyBtn = document.createElement('button');
    copyBtn.type = 'button';
    copyBtn.className = 'btn';
    copyBtn.textContent = 'Copy JSON';
    copyBtn.addEventListener('click', async () => {
        try {
            await navigator.clipboard.writeText(text);
            if (typeof showFlashMessage === 'function') {
                showFlashMessage('JSON copied to clipboard.', 'success');
            }
        } catch {
            if (typeof showFlashMessage === 'function') {
                showFlashMessage('Failed to copy JSON.', 'error');
            }
        }
    });

    const closeBtn = document.createElement('button');
    closeBtn.type = 'button';
    closeBtn.className = 'btn cancel';
    closeBtn.textContent = 'Close';
    closeBtn.addEventListener('click', closeModal);

    buttons.appendChild(copyBtn);
    buttons.appendChild(closeBtn);
    content.appendChild(buttons);

    modal.appendChild(content);
    _mountModal(modal);
}
