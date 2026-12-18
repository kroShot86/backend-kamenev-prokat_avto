const API_BASE = '/api';
let csrfToken = '';


function showError(elementId, message) {
    const el = document.getElementById(elementId);
    if (el) el.textContent = message;
}

function clearError(elementId) {
    showError(elementId, '');
}


function renderCar(car, container, showActions = false) {
    const div = document.createElement('div');
    div.className = 'car';

    const title = document.createElement('strong');
    title.textContent = `${car.brand} ${car.model}`;

    const price = document.createElement('p');
    price.textContent = `Цена: ${car.price_per_day} руб/день`;

    const owner = document.createElement('p');
    owner.textContent = `Владелец ID: ${car.owner_id}`;

    div.appendChild(title);
    div.appendChild(price);
    div.appendChild(owner);

    if (showActions) {
        const editBtn = document.createElement('button');
        editBtn.textContent = 'Редактировать';
        editBtn.className = 'edit-btn';
        editBtn.onclick = () => startEdit(car);
        div.appendChild(editBtn);


        const delBtn = document.createElement('button');
        delBtn.textContent = 'Удалить';
        delBtn.className = 'delete-btn';
        delBtn.onclick = () => deleteCar(car.id);
        div.appendChild(delBtn);


        const rentalsBtn = document.createElement('button');
        rentalsBtn.textContent = 'Аренды';
        rentalsBtn.className = 'rentals-btn';
        rentalsBtn.onclick = () => showRentals(car.id);
        div.appendChild(rentalsBtn);
    }

    container.appendChild(div);
}


async function loadCars() {
    try {
        const response = await fetch(`${API_BASE}/cars`);
        if (!response.ok) throw new Error(`Ошибка загрузки: ${response.status}`);
        const cars = await response.json();

        const list = document.getElementById('cars-list');
        list.innerHTML = '';
        cars.forEach(car => renderCar(car, list, true));
    } catch (err) {
        showError('create-error', err.message);
    }
}

async function loadPublicCars() {
    try {
        const response = await fetch(`${API_BASE}/cars`);
        if (!response.ok) throw new Error(`Ошибка загрузки: ${response.status}`);
        const cars = await response.json();

        const list = document.getElementById('public-cars-list');
        list.innerHTML = '';
        cars.forEach(car => renderCar(car, list, false));
    } catch (err) {
        console.error('Ошибка загрузки публичного списка:', err);
    }
}


document.getElementById('login-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    clearError('login-error');

    const username = document.getElementById('username').value;
    const password = document.getElementById('password').value;

    try {
        const response = await fetch('/auth/session', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ username, password })
        });

        if (!response.ok) {
            const errData = await response.json().catch(() => ({}));
            throw new Error(errData.error || 'Неверный логин или пароль');
        }

        csrfToken = response.headers.get('X-CSRFToken') || '';
        document.getElementById('login-section').style.display = 'none';
        document.getElementById('app-section').style.display = 'block';

        await loadCars();
        await loadPublicCars();
    } catch (err) {
        showError('login-error', err.message);
    }
});


let editingCarId = null;

function startEdit(car) {
    editingCarId = car.id;
    document.getElementById('editing-id').value = car.id;
    document.getElementById('brand').value = car.brand;
    document.getElementById('model').value = car.model;
    document.getElementById('price').value = car.price_per_day;
    document.getElementById('cancel-edit-btn').style.display = 'inline-block';
}

document.getElementById('cancel-edit-btn').addEventListener('click', () => {
    editingCarId = null;
    document.getElementById('editing-id').value = '';
    document.getElementById('create-form').reset();
    document.getElementById('cancel-edit-btn').style.display = 'none';
});

document.getElementById('create-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    clearError('create-error');

    const brand = document.getElementById('brand').value;
    const model = document.getElementById('model').value;
    const price = parseInt(document.getElementById('price').value, 10);
    const editId = document.getElementById('editing-id').value;

    const url = editId ? `${API_BASE}/cars/${editId}` : `${API_BASE}/cars`;
    const method = editId ? 'PATCH' : 'POST';

    try {
        const response = await fetch(url, {
            method: method,
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': csrfToken
            },
            body: JSON.stringify({ brand, model, price_per_day: price })
        });

        if (!response.ok) {
            const errData = await response.json().catch(() => ({}));
            const msg = errData.error ? `${errData.error} (поле: ${errData.field})` : `Ошибка ${response.status}`;
            throw new Error(msg);
        }

        document.getElementById('create-form').reset();
        document.getElementById('editing-id').value = '';
        document.getElementById('cancel-edit-btn').style.display = 'none';
        editingCarId = null;

        await loadCars();
        await loadPublicCars();
    } catch (err) {
        showError('create-error', err.message);
    }
});


async function deleteCar(id) {
    if (!confirm('Удалить машину?')) return;
    try {
        const response = await fetch(`${API_BASE}/cars/${id}`, {
            method: 'DELETE',
            headers: { 'X-CSRFToken': csrfToken }
        });
        if (!response.ok) {
            const errData = await response.json().catch(() => ({}));
            throw new Error(errData.error || `Ошибка удаления: ${response.status}`);
        }
        await loadCars();
        await loadPublicCars();
    } catch (err) {
        showError('create-error', err.message);
    }
}


async function showRentals(carId) {
    const section = document.getElementById('rentals-section');
    section.style.display = 'block';
    document.getElementById('rentals-car-id').textContent = carId;
    document.getElementById('rental-form').dataset.carId = carId;

    await loadRentals(carId);
}

async function loadRentals(carId) {
    try {
        const response = await fetch(`${API_BASE}/cars/${carId}/rentals`);
        if (!response.ok) throw new Error(`Ошибка загрузки аренд: ${response.status}`);
        const rentals = await response.json();

        const list = document.getElementById('rentals-list');
        list.innerHTML = '';

        if (rentals.length === 0) {
            list.textContent = 'Нет аренд.';
            return;
        }

        rentals.forEach(r => {
            const div = document.createElement('div');
            div.className = 'car';
            const text = document.createElement('p');
            text.textContent = `Арендатор: ${r.renter_name}, Дата: ${r.taken_at}`;
            div.appendChild(text);
            list.appendChild(div);
        });
    } catch (err) {
        showError('rental-error', err.message);
    }
}

document.getElementById('rental-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    clearError('rental-error');
    const carId = e.target.dataset.carId;
    const renterName = document.getElementById('renter-name').value;
    const takenAt = document.getElementById('taken-at').value;

    try {
        const response = await fetch(`${API_BASE}/cars/${carId}/rentals`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': csrfToken
            },
            body: JSON.stringify({ renter_name: renterName, taken_at: takenAt })
        });

        if (!response.ok) {
            const errData = await response.json().catch(() => ({}));
            throw new Error(errData.error || `Ошибка создания аренды: ${response.status}`);
        }

        document.getElementById('rental-form').reset();
        await loadRentals(carId);
    } catch (err) {
        showError('rental-error', err.message);
    }
});

document.getElementById('close-rentals-btn').addEventListener('click', () => {
    document.getElementById('rentals-section').style.display = 'none';
});


document.getElementById('logout-btn').addEventListener('click', async () => {
    await fetch('/auth/logout', { method: 'POST' });
    csrfToken = '';
    document.getElementById('login-section').style.display = 'block';
    document.getElementById('app-section').style.display = 'none';
    document.getElementById('cars-list').innerHTML = '';
    document.getElementById('rentals-section').style.display = 'none';
    loadPublicCars();
});


loadPublicCars();