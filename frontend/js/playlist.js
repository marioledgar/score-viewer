// playlist.js
import { showToast, createPlaylist as apiCreatePlaylist } from './api.js';

let playlists = [];
let activePlaylist = null;
let onFilterCallback = null;
let isCreatingNew = false;

export async function initPlaylistPanel(onFilter) {
    onFilterCallback = onFilter;

    // Toggle button
    document.getElementById('playlist-toggle-btn').addEventListener('click', togglePanel);

    // New playlist button
    document.getElementById('playlist-new-btn').addEventListener('click', showNewPlaylistInput);

    // Close dropdown on outside click
    document.addEventListener('click', (e) => {
        if (!e.target.closest('.playlist-dropdown') && !e.target.closest('.playlist-item-menu-btn')) {
            closeAllDropdowns();
        }
    });

    await refreshPlaylists();
}

export async function refreshPlaylists() {
    try {
        const response = await fetch('/api/playlists');
        if (!response.ok) throw new Error('Failed to fetch playlists');
        playlists = await response.json();
    } catch (e) {
        console.error('Failed to load playlists', e);
        playlists = [];
    }
    renderPlaylistList();
}

function togglePanel() {
    document.body.classList.toggle('playlist-panel-open');
    const btn = document.getElementById('playlist-toggle-btn');
    btn.classList.toggle('playlist-active');
}

export function isPanelOpen() {
    return document.body.classList.contains('playlist-panel-open');
}

function renderPlaylistList() {
    const list = document.getElementById('playlist-list');
    list.innerHTML = '';

    // "All Scores" item
    const allItem = document.createElement('div');
    allItem.className = `playlist-item playlist-item-all ${activePlaylist === null ? 'active' : ''}`;
    allItem.innerHTML = `
        <span class="playlist-item-icon">♪</span>
        <span class="playlist-item-name">All Scores</span>
    `;
    allItem.addEventListener('click', () => {
        activePlaylist = null;
        renderPlaylistList();
        if (onFilterCallback) onFilterCallback('');
    });
    list.appendChild(allItem);

    // Playlist items
    playlists.forEach(pl => {
        const item = document.createElement('div');
        item.className = `playlist-item ${activePlaylist === pl.name ? 'active' : ''}`;
        item.innerHTML = `
            <span class="playlist-item-icon">🎵</span>
            <span class="playlist-item-name">${escapeHtml(pl.name)}</span>
            <span class="playlist-item-count">${pl.count}</span>
            <button class="playlist-item-menu-btn" title="Options">⋯</button>
        `;

        // Click the item to filter
        item.addEventListener('click', (e) => {
            if (e.target.closest('.playlist-item-menu-btn') || e.target.closest('.playlist-dropdown')) return;
            activePlaylist = pl.name;
            renderPlaylistList();
            if (onFilterCallback) onFilterCallback(`playlist:"${pl.name}"`);
        });

        // Menu button
        const menuBtn = item.querySelector('.playlist-item-menu-btn');
        menuBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            closeAllDropdowns();
            showDropdown(item, pl);
        });

        list.appendChild(item);
    });
}

function showDropdown(item, pl) {
    // Remove existing dropdowns
    closeAllDropdowns();

    const dropdown = document.createElement('div');
    dropdown.className = 'playlist-dropdown';
    dropdown.innerHTML = `
        <button class="playlist-dropdown-item rename-btn">✏️ Rename</button>
        <button class="playlist-dropdown-item danger delete-btn">🗑️ Delete</button>
    `;

    dropdown.querySelector('.rename-btn').addEventListener('click', (e) => {
        e.stopPropagation();
        closeAllDropdowns();
        startRename(item, pl);
    });

    dropdown.querySelector('.delete-btn').addEventListener('click', async (e) => {
        e.stopPropagation();
        closeAllDropdowns();
        await deletePlaylist(pl.name);
    });

    item.appendChild(dropdown);
}

function closeAllDropdowns() {
    document.querySelectorAll('.playlist-dropdown').forEach(d => d.remove());
}

function startRename(item, pl) {
    const nameEl = item.querySelector('.playlist-item-name');
    const oldName = pl.name;

    const input = document.createElement('input');
    input.className = 'playlist-rename-input';
    input.type = 'text';
    input.value = oldName;

    nameEl.replaceWith(input);
    input.focus();
    input.select();

    const finishRename = async () => {
        const newName = input.value.trim();
        if (newName && newName !== oldName) {
            try {
                const response = await fetch(`/api/playlists/${encodeURIComponent(oldName)}`, {
                    method: 'PUT',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ new_name: newName })
                });
                if (!response.ok) throw new Error('Failed to rename playlist');
                showToast(`Playlist renamed to "${newName}"`, 'success');
                if (activePlaylist === oldName) {
                    activePlaylist = newName;
                    if (onFilterCallback) onFilterCallback(`playlist:"${newName}"`);
                }
                await refreshPlaylists();
            } catch (err) {
                showToast(err.message, 'error');
                await refreshPlaylists();
            }
        } else {
            // Revert
            await refreshPlaylists();
        }
    };

    input.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
            e.preventDefault();
            finishRename();
        } else if (e.key === 'Escape') {
            refreshPlaylists();
        }
    });

    input.addEventListener('blur', finishRename, { once: true });
}

async function deletePlaylist(name) {
    // Use the custom confirm dialog if available
    const confirmed = typeof window.showConfirmDialog === 'function'
        ? await window.showConfirmDialog('Delete Playlist', `Remove the playlist "${name}" from all scores? The scores themselves will not be deleted.`)
        : confirm(`Remove the playlist "${name}" from all scores?`);

    if (!confirmed) return;

    try {
        const response = await fetch(`/api/playlists/${encodeURIComponent(name)}`, { method: 'DELETE' });
        if (!response.ok) throw new Error('Failed to delete playlist');
        showToast(`Playlist "${name}" removed`, 'info');
        if (activePlaylist === name) {
            activePlaylist = null;
            if (onFilterCallback) onFilterCallback('');
        }
        await refreshPlaylists();
    } catch (err) {
        showToast(err.message, 'error');
    }
}

export function showNewPlaylistInput() {
    if (!isPanelOpen()) {
        togglePanel();
    }
    if (isCreatingNew) return;
    isCreatingNew = true;

    const list = document.getElementById('playlist-list');
    const row = document.createElement('div');
    row.className = 'playlist-new-input-row';
    row.innerHTML = `
        <input type="text" class="playlist-new-input" placeholder="Playlist name..." autofocus style="flex: 1; min-width: 0; box-sizing: border-box;">
        <button class="playlist-new-confirm" title="Save" tabindex="-1">✅</button>
    `;

    // Insert after header area (first child)
    list.insertBefore(row, list.children[1] || null);

    const input = row.querySelector('.playlist-new-input');
    const confirmBtn = row.querySelector('.playlist-new-confirm');

    input.focus();

    let isSaving = false;
    const savePlaylist = async () => {
        if (isSaving) return;
        isSaving = true;

        const name = input.value.trim();
        if (name) {
            try {
                await apiCreatePlaylist(name);
                activePlaylist = name;
                if (onFilterCallback) onFilterCallback(`playlist:"${name}"`);
                await refreshPlaylists();
            } catch (err) {
                console.error(err);
            }
        }
        row.remove();
        isCreatingNew = false;
    };

    input.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
            e.preventDefault();
            savePlaylist();
        } else if (e.key === 'Escape') {
            row.remove();
            isCreatingNew = false;
        }
    });

    confirmBtn.addEventListener('click', () => {
        savePlaylist();
    });

    input.addEventListener('blur', (e) => {
        if (e.relatedTarget === confirmBtn) return;
        // Delay slightly to check if we are doing something else
        setTimeout(() => {
            if (isCreatingNew) savePlaylist();
        }, 150);
    });
}


function escapeHtml(unsafe) {
    if (!unsafe) return '';
    return String(unsafe)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#039;');
}

export function setActivePlaylist(name) {
    activePlaylist = name;
    renderPlaylistList();
    if (onFilterCallback) onFilterCallback(name ? `playlist:"${name}"` : '');
}

