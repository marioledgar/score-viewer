// app.js
import { initTheme, toggleTheme } from './theme.js';
import { initShortcuts } from './shortcuts.js';
import { initSearch } from './search.js';
import { renderGrid, showLoading, hideLoading, showEmpty, renderPlaylistFolders } from './grid.js';
import { initViewer, openViewer, closeViewer, isViewerOpen } from './viewer.js';
import { initForm, openNewForm, openEditForm, closeForm, isFormOpen } from './form.js';
import { initPlaylistPanel, refreshPlaylists, isPanelOpen, setActivePlaylist, showNewPlaylistInput } from './playlist.js';
import { initPalette } from './palette.js';
import { initShareModal, openShareModal, closeShareModal, isShareModalOpen } from './share.js';
import * as api from './api.js';
import { initPractice, openPractice, closePractice, isPracticeOpen } from './practice.js';


let currentQuery = '';
let allScores = [];
let allPlaylists = [];

document.addEventListener('DOMContentLoaded', () => {
    // 1. Theme
    initTheme();
    initPractice();
    
    // 2. Viewer
    initViewer();
    
    // 3. Share Modal
    initShareModal();
    
    // 4. Search
    initSearch((query) => {
        currentQuery = query;
        loadScores();
    });
    
    // 4. Form
    initForm(() => {
        loadScores(); // Reload on save
        refreshPlaylists(); // Refresh playlist counts
    });
    
    // 5. Playlist Panel
    initPlaylistPanel((filterQuery) => {
        currentQuery = filterQuery;
        document.getElementById('search-input').value = filterQuery;
        loadScores();
    });
    
    // 6. Buttons
    document.getElementById('theme-toggle').addEventListener('click', toggleTheme);
    document.getElementById('new-score-btn').addEventListener('click', openNewForm);
    
    const viewToggleBtn = document.getElementById('view-toggle-btn');
    const viewToggleIcon = document.getElementById('view-toggle-icon');
    const scoresGrid = document.getElementById('scores-grid');
    
    const iconGrid = '<rect x="3" y="3" width="7" height="7"></rect><rect x="14" y="3" width="7" height="7"></rect><rect x="14" y="14" width="7" height="7"></rect><rect x="3" y="14" width="7" height="7"></rect>';
    const iconList = '<line x1="8" y1="6" x2="21" y2="6"></line><line x1="8" y1="12" x2="21" y2="12"></line><line x1="8" y1="18" x2="21" y2="18"></line><line x1="3" y1="6" x2="3.01" y2="6"></line><line x1="3" y1="12" x2="3.01" y2="12"></line><line x1="3" y1="18" x2="3.01" y2="18"></line>';
    
    function setViewMode(mode) {
        if (!scoresGrid) return;
        if (mode === 'list') {
            scoresGrid.classList.add('list-view');
            if (viewToggleIcon) viewToggleIcon.innerHTML = iconGrid; // Show Grid icon to switch back
            localStorage.setItem('view-mode', 'list');
        } else {
            scoresGrid.classList.remove('list-view');
            if (viewToggleIcon) viewToggleIcon.innerHTML = iconList; // Show List icon to switch to list
            localStorage.setItem('view-mode', 'grid');
        }
    }
    
    setViewMode(localStorage.getItem('view-mode') === 'list' ? 'list' : 'grid');
    
    if (viewToggleBtn) {
        viewToggleBtn.addEventListener('click', () => {
            const isList = scoresGrid.classList.contains('list-view');
            setViewMode(isList ? 'grid' : 'list');
        });
    }

    window.toggleViewMode = () => {
        if(scoresGrid) {
            const isList = scoresGrid.classList.contains('list-view');
            setViewMode(isList ? 'grid' : 'list');
        }
    };

    document.getElementById('rescan-btn').addEventListener('click', async () => {
        const btn = document.getElementById('rescan-btn');
        btn.style.opacity = '0.5';
        await api.rescanScores();
        btn.style.opacity = '1';
        loadScores();
        refreshPlaylists();
    });
    
    // 7. Shortcuts
    initShortcuts({
        onSearch: () => document.getElementById('search-input').focus(),
        onEscape: () => {
            const detailModal = document.getElementById('detail-modal');
            const playlistScoresModal = document.getElementById('playlist-scores-modal');
            if (isPracticeOpen()) {
                closePractice();
            } else if (isShareModalOpen()) {
                closeShareModal();
            } else if (isViewerOpen()) {
                closeViewer();
            } else if (isFormOpen()) {
                closeForm();
            } else if (detailModal && !detailModal.hidden) {
                detailModal.hidden = true;
            } else if (playlistScoresModal && !playlistScoresModal.hidden) {
                playlistScoresModal.hidden = true;
            } else {
                const search = document.getElementById('search-input');
                if (search.value) {
                    search.value = '';
                    currentQuery = '';
                    loadScores();
                }
                search.blur();
            }
        },
        onToggleTheme: toggleTheme,
        onNewScore: openNewForm,
        onPrevPage: () => { if(isViewerOpen()) { import('./viewer.js').then(v => v.onPrevPage()); } },
        onNextPage: () => { if(isViewerOpen()) { import('./viewer.js').then(v => v.onNextPage()); } },
        onTogglePlaylist: () => {
            document.getElementById('playlist-toggle-btn').click();
        }
    });

    // Playlist manage scores button click
    const manageScoresBtn = document.getElementById('playlist-manage-scores-btn');
    if (manageScoresBtn) {
        manageScoresBtn.addEventListener('click', () => {
            let activePlaylistName = null;
            if (currentQuery && currentQuery.startsWith('playlist:')) {
                const match = currentQuery.match(/playlist:"([^"]+)"/) || currentQuery.match(/playlist:(.+)/);
                if (match) activePlaylistName = match[1];
            }
            if (activePlaylistName) {
                openPlaylistScoresModal(activePlaylistName);
            }
        });
    }
    
    // Playlist scores modal close
    const playScoresClose = document.getElementById('playlist-scores-close');
    const playScoresCancel = document.getElementById('playlist-scores-cancel');
    const playScoresModal = document.getElementById('playlist-scores-modal');
    if (playScoresClose && playScoresModal) playScoresClose.addEventListener('click', () => playScoresModal.hidden = true);
    if (playScoresCancel && playScoresModal) playScoresCancel.addEventListener('click', () => playScoresModal.hidden = true);
    
    // 8. Command Palette
    initPalette({
        onNewScore: openNewForm,
        onNewPlaylist: showNewPlaylistInput,
        onToggleTheme: toggleTheme,
        onToggleView: window.toggleViewMode,
        onRescan: () => document.getElementById('rescan-btn').click(),
        onEmailSettings: () => {
            openShareModal({ score: null, filePath: '', filename: '' });
            document.getElementById('share-tab-settings-btn')?.click();
        }
    }, 
    () => allScores, 
    () => allPlaylists, 
    (score) => {
        // Find the card and click it, or simulate opening details
        currentQuery = `title:"${score.title}"`;
        document.getElementById('search-input').value = currentQuery;
        loadScores();
    }, 
    (playlistName) => {
        currentQuery = `playlist:"${playlistName}"`;
        document.getElementById('search-input').value = currentQuery;
        loadScores();
        setActivePlaylist(playlistName);
    });
    
    // 9. Initial Load
    loadScores();
});

async function loadScores() {
    const spinner = document.getElementById('search-spinner');
    showLoading();
    if (spinner) spinner.hidden = false;

    try {
        const [scores, playlists] = await Promise.all([
            api.fetchScores(currentQuery),
            api.fetchPlaylists()
        ]);
        allScores = scores;
        allPlaylists = playlists;
        hideLoading();
        
        // Define actions object to pass down to grid
        const actions = {
            openViewer: (path, name, files, score) => openViewer(path, name, files, score),
            openNative: (path) => api.openInNativeApp(path),
            sharePdf: (params) => openShareModal(params),
            editScore: (score) => openEditForm(score),
            startPractice: openPractice,
            deleteScore: async (id) => {
                await api.deleteScore(id);
                loadScores();
                refreshPlaylists();
            }
        };
        
        renderGrid(scores, actions);

        // Show/hide folders section based on whether we are in main view (no search/filter)
        const foldersSection = document.getElementById('folders-section');
        if (foldersSection) {
            if (!currentQuery && playlists && playlists.length > 0) {
                foldersSection.hidden = false;
                renderPlaylistFolders(playlists, (name) => {
                    setActivePlaylist(name);
                });
            } else {
                foldersSection.hidden = true;
            }
        }

        // Show/hide playlist header if we are inside a playlist
        const playlistHeader = document.getElementById('playlist-header');
        const playlistTitle = document.getElementById('playlist-header-title');
        let activePlaylistName = null;
        if (currentQuery && currentQuery.startsWith('playlist:')) {
            const match = currentQuery.match(/playlist:"([^"]+)"/) || currentQuery.match(/playlist:(.+)/);
            if (match) activePlaylistName = match[1];
        }
        if (playlistHeader && playlistTitle) {
            if (activePlaylistName) {
                playlistTitle.textContent = activePlaylistName;
                playlistHeader.hidden = false;
            } else {
                playlistHeader.hidden = true;
            }
        }
    } catch (e) {
        hideLoading();
        showEmpty(true);
        console.error("Failed to load scores:", e);
    } finally {
        if (spinner) spinner.hidden = true;
    }
}

async function openPlaylistScoresModal(playlistName) {
    const modal = document.getElementById('playlist-scores-modal');
    const container = document.getElementById('playlist-scores-list');
    const title = document.getElementById('playlist-scores-modal-title');
    
    if (!modal || !container || !title) return;
    
    title.textContent = `Manage Scores in "${playlistName}"`;
    container.innerHTML = '<div style="padding: 10px; text-align: center; color: var(--text-muted);">Loading scores...</div>';
    modal.hidden = false;
    
    try {
        const allScores = await api.fetchScores('');
        container.innerHTML = '';
        
        if (!allScores || allScores.length === 0) {
            container.innerHTML = '<div style="padding: 10px; text-align: center; color: var(--text-muted);">No scores in library.</div>';
            return;
        }
        
        allScores.forEach(score => {
            const isChecked = (score.playlists || []).includes(playlistName);
            
            const item = document.createElement('div');
            item.className = 'playlist-checklist-item';
            
            const checkbox = document.createElement('input');
            checkbox.type = 'checkbox';
            checkbox.className = 'playlist-checklist-checkbox score-playlist-checkbox';
            checkbox.id = `chk-score-${score.id}`;
            checkbox.value = score.id;
            checkbox.checked = isChecked;
            
            const label = document.createElement('label');
            label.className = 'playlist-checklist-label';
            label.htmlFor = checkbox.id;
            label.innerHTML = `<strong>${escapeHtml(score.title)}</strong> <span style="font-size: 0.8rem; color: var(--text-muted); margin-left: 6px;">by ${escapeHtml(score.composer || 'Unknown')}</span>`;
            
            item.appendChild(checkbox);
            item.appendChild(label);
            
            item.addEventListener('click', (e) => {
                if (e.target !== checkbox && e.target !== label && !label.contains(e.target)) {
                    checkbox.checked = !checkbox.checked;
                }
            });
            
            container.appendChild(item);
        });
        
        // Save button listener
        const saveBtn = document.getElementById('playlist-scores-save');
        const newSaveBtn = saveBtn.cloneNode(true);
        saveBtn.parentNode.replaceChild(newSaveBtn, saveBtn);
        
        newSaveBtn.addEventListener('click', async () => {
            newSaveBtn.disabled = true;
            newSaveBtn.textContent = 'Saving...';
            
            try {
                const checkedCheckboxes = container.querySelectorAll('.score-playlist-checkbox');
                const updatePromises = [];
                
                for (const checkbox of checkedCheckboxes) {
                    const scoreId = checkbox.value;
                    const isChecked = checkbox.checked;
                    const score = allScores.find(s => s.id === scoreId);
                    
                    if (!score) continue;
                    
                    const originallyHas = (score.playlists || []).includes(playlistName);
                    
                    if (isChecked !== originallyHas) {
                        let newPlaylists = [...(score.playlists || [])];
                        if (isChecked) {
                            newPlaylists.push(playlistName);
                        } else {
                            newPlaylists = newPlaylists.filter(p => p !== playlistName);
                        }
                        
                        const updateData = {
                            title: score.title,
                            composer: score.composer,
                            type: score.type,
                            period: score.period,
                            year: score.year,
                            date: score.date,
                            catalog: score.catalog,
                            opus: score.opus,
                            number_of_movements: score.number_of_movements,
                            movements: score.movements,
                            playlists: newPlaylists,
                            details: score.details,
                            instrumentation: score.instrumentation,
                            files: score.files
                        };
                        
                        updatePromises.push(api.updateScore(scoreId, updateData));
                    }
                }
                
                if (updatePromises.length > 0) {
                    await Promise.all(updatePromises);
                    api.showToast(`Updated ${updatePromises.length} scores successfully`, 'success');
                }
                
                modal.hidden = true;
                loadScores();
                refreshPlaylists();
                
            } catch (err) {
                console.error("Failed to save playlist scores changes:", err);
                api.showToast("An error occurred while saving", "error");
            } finally {
                newSaveBtn.disabled = false;
                newSaveBtn.textContent = 'Save Changes';
            }
        });
        
    } catch (e) {
        console.error("Failed to load scores for playlist modal:", e);
        container.innerHTML = '<div style="padding: 10px; text-align: center; color: var(--text-muted);">Error loading scores.</div>';
    }
}

function escapeHtml(unsafe) {
    if (!unsafe) return '';
    return String(unsafe)
         .replace(/&/g, "&amp;")
         .replace(/</g, "&lt;")
         .replace(/>/g, "&gt;")
         .replace(/"/g, "&quot;")
         .replace(/'/g, "&#039;");
}

