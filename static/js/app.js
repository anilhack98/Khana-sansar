function getCookie(name) {
    const cookies = document.cookie ? document.cookie.split(';') : [];
    for (let i = 0; i < cookies.length; i++) {
        const cookie = cookies[i].trim();
        if (cookie.startsWith(name + '=')) {
            return decodeURIComponent(cookie.substring(name.length + 1));
        }
    }
    return '';
}

function updateCartSummary(amounts) {
    if (!amounts) return;
    const subtotalEl = document.getElementById('subtotal');
    const totalEl = document.getElementById('total');
    if (subtotalEl) subtotalEl.textContent = amounts.subtotal;
    if (totalEl) totalEl.textContent = amounts.grand_total;

    if (amounts.tax_dict) {
        Object.entries(amounts.tax_dict).forEach(([taxType, pctMap]) => {
            const firstVal = Object.values(pctMap)[0];
            const el = document.getElementById(`tax-${taxType}`);
            if (el && firstVal !== undefined) el.textContent = firstVal;
        });
    }
}

async function postAction(url, body = null) {
    const headers = {
        'X-CSRFToken': getCookie('csrftoken'),
        'X-Requested-With': 'XMLHttpRequest',
    };
    const options = { method: 'POST', headers };
    if (body instanceof FormData) {
        options.body = body;
    }
    const response = await fetch(url, options);
    const data = await response.json();
    return { ok: response.ok, status: response.status, data };
}

function showNotice(message, type = 'info') {
    const container = document.getElementById('js-toast-container');
    if (!container) {
        alert(message);
        return;
    }
    const div = document.createElement('div');
    div.className = `alert alert-${type} alert-dismissible fade show shadow-sm`;
    div.role = 'alert';
    div.innerHTML = `${message}<button type="button" class="btn-close" data-bs-dismiss="alert"></button>`;
    container.appendChild(div);
    setTimeout(() => div.remove(), 3500);
}

// Optional Google Places Autocomplete (Nepal default)
window.initAutoComplete = function () {
    const input = document.getElementById('id_address');
    if (!input || !window.google || !google.maps || !google.maps.places) return;

    const autocomplete = new google.maps.places.Autocomplete(input, {
        types: ['geocode', 'establishment'],
        componentRestrictions: { country: ['np'] },
    });

    autocomplete.addListener('place_changed', () => {
        const place = autocomplete.getPlace();
        if (!place || !place.geometry) return;

        const latEl = document.getElementById('id_latitude');
        const lngEl = document.getElementById('id_longitude');
        if (latEl) latEl.value = place.geometry.location.lat();
        if (lngEl) lngEl.value = place.geometry.location.lng();

        let postalCode = '';
        (place.address_components || []).forEach((component) => {
            if (component.types.includes('country')) {
                const el = document.getElementById('id_country');
                if (el) el.value = component.long_name;
            }
            if (component.types.includes('administrative_area_level_1')) {
                const el = document.getElementById('id_state');
                if (el) el.value = component.long_name;
            }
            if (component.types.includes('locality')) {
                const el = document.getElementById('id_city');
                if (el) el.value = component.long_name;
            }
            if (component.types.includes('postal_code')) {
                postalCode = component.long_name;
            }
        });
        const pinEl = document.getElementById('id_pin_code');
        if (pinEl) pinEl.value = postalCode;
    });
};

document.addEventListener('DOMContentLoaded', () => {
    // Add to cart (POST with CSRF)
    document.querySelectorAll('.add-to-cart').forEach((btn) => {
        btn.addEventListener('click', async (e) => {
            e.preventDefault();
            const url = btn.dataset.url;
            const foodId = btn.dataset.id;
            const { ok, status, data } = await postAction(url);
            if (status === 401) {
                showNotice(data.message, 'warning');
                setTimeout(() => { window.location.href = '/login/'; }, 900);
                return;
            }
            if (!ok) {
                showNotice(data.message || 'Could not update cart.', 'danger');
                return;
            }
            const counter = document.getElementById('cart-counter');
            if (counter) counter.textContent = data.cart_counter;
            const qtyEl = document.getElementById(`qty-${foodId}`);
            if (qtyEl) qtyEl.textContent = data.qty;
            updateCartSummary(data.cart_amount);
        });
    });

    // Decrease cart (POST with CSRF)
    document.querySelectorAll('.decrease-cart').forEach((btn) => {
        btn.addEventListener('click', async (e) => {
            e.preventDefault();
            const url = btn.dataset.url;
            const foodId = btn.dataset.id;
            const cartId = btn.dataset.cartId;
            const { ok, status, data } = await postAction(url);
            if (status === 401) {
                showNotice(data.message, 'warning');
                setTimeout(() => { window.location.href = '/login/'; }, 900);
                return;
            }
            if (!ok) {
                showNotice(data.message || 'Could not update cart.', 'danger');
                return;
            }
            const counter = document.getElementById('cart-counter');
            if (counter) counter.textContent = data.cart_counter;
            const qtyEl = document.getElementById(`qty-${foodId}`);
            if (qtyEl) qtyEl.textContent = data.qty;
            updateCartSummary(data.cart_amount);

            if (data.qty === 0 && cartId) {
                const row = document.getElementById(`cart-item-${cartId}`);
                if (row) row.remove();
            }
            if (data.cart_counter === 0) {
                const emptyBox = document.getElementById('empty-cart-box');
                if (emptyBox) emptyBox.classList.remove('d-none');
            }
        });
    });

    // Delete cart item (POST with CSRF)
    document.querySelectorAll('.delete-cart').forEach((btn) => {
        btn.addEventListener('click', async (e) => {
            e.preventDefault();
            const url = btn.dataset.url;
            const cartId = btn.dataset.cartId;
            const { ok, data } = await postAction(url);
            if (!ok) {
                showNotice(data.message || 'Could not remove item.', 'danger');
                return;
            }
            const counter = document.getElementById('cart-counter');
            if (counter) counter.textContent = data.cart_counter;
            const row = document.getElementById(`cart-item-${cartId}`);
            if (row) row.remove();
            updateCartSummary(data.cart_amount);
            showNotice(data.message, 'success');
            if (data.cart_counter === 0) {
                const emptyBox = document.getElementById('empty-cart-box');
                if (emptyBox) emptyBox.classList.remove('d-none');
            }
        });
    });

    // Vendor: Add opening hour (POST with CSRF, no eval)
    const addHourForm = document.getElementById('opening-hour-form');
    if (addHourForm) {
        addHourForm.addEventListener('submit', async (e) => {
            e.preventDefault();
            const day = document.getElementById('id_day').value;
            const fromHour = document.getElementById('id_from_hour').value;
            const toHour = document.getElementById('id_to_hour').value;
            const isClosed = document.getElementById('id_is_closed').checked;

            if (!day || (!isClosed && (!fromHour || !toHour))) {
                showNotice('Please select a day and opening/closing hours (or mark Closed).', 'warning');
                return;
            }

            const formData = new FormData();
            formData.append('day', day);
            formData.append('from_hour', fromHour);
            formData.append('to_hour', toHour);
            formData.append('is_closed', isClosed ? 'true' : 'false');

            const { ok, data } = await postAction(addHourForm.dataset.url, formData);
            if (!ok) {
                showNotice(data.message || 'Could not save opening hour.', 'danger');
                return;
            }

            const tbody = document.getElementById('opening-hours-body');
            if (tbody) {
                const tr = document.createElement('tr');
                tr.id = `hour-${data.id}`;
                const hoursText = data.is_closed ? 'Closed' : `${data.from_hour} - ${data.to_hour}`;
                tr.innerHTML = `
                    <td class="fw-semibold">${data.day}</td>
                    <td>${hoursText}</td>
                    <td class="text-end">
                        <button type="button" class="btn btn-sm btn-outline-danger remove-hour"
                                data-url="/vendor/opening-hours/remove/${data.id}/">Remove</button>
                    </td>`;
                tbody.appendChild(tr);
            }
            addHourForm.reset();
            showNotice('Opening hour added.', 'success');
        });
    }

    // Vendor: Remove opening hour (POST with CSRF, delegated)
    document.addEventListener('click', async (e) => {
        const btn = e.target.closest('.remove-hour');
        if (!btn) return;
        e.preventDefault();
        const { ok, data } = await postAction(btn.dataset.url);
        if (ok) {
            const row = document.getElementById(`hour-${data.id}`);
            if (row) row.remove();
            showNotice('Opening hour removed.', 'info');
        } else {
            showNotice(data.message || 'Could not remove hour.', 'danger');
        }
    });
});
