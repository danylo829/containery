const saveBtn = document.getElementById('save-btn');
const deleteBtn = document.getElementById('delete-btn');

if (saveBtn) {
    saveBtn.addEventListener('click', function (e) {
        e.preventDefault();
        const roleForm = document.getElementById('role-form');
        if (roleForm) roleForm.submit();
    });
}

if (deleteBtn) {
    deleteBtn.addEventListener('click', function() {
        const id = this.getAttribute('data-id');
        openModal(`/role/delete?id=${encodeURIComponent(id)}`, 'DELETE', 'Are you sure you want to delete this role?', '/role/list');
    });
}

document.querySelectorAll('.toggle-category').forEach(toggleCheckbox => {
    toggleCheckbox.addEventListener('change', () => {
        const category = toggleCheckbox.getAttribute('data-category');
        document.querySelectorAll(`.category-checkbox[data-category="${category}"]`).forEach(checkbox => {
            checkbox.checked = toggleCheckbox.checked;
        });
    });
});
