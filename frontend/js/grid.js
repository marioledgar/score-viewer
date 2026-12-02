// grid.js
import { getThumbnailUrl, compressScoreFile, isAudioFile } from './api.js';

export function showLoading() {
    document.getElementById('loading-state').hidden = false;
    document.getElementById('scores-grid').hidden = true;
    document.getElementById('empty-state').hidden = true;
    
    // Create skeletons if not already there
    const container = document.getElementById('loading-state');
    if (container.children.length === 0) {
        for (let i = 0; i < 8; i++) {
            const skel = document.createElement('div');
            skel.className = 'skeleton skeleton-card';
            container.appendChild(skel);
        }
    }
}

export function hideLoading() {
    document.getElementById('loading-state').hidden = true;
    document.getElementById('scores-grid').hidden = false;
}

export function showEmpty(show) {
    document.getElementById('empty-state').hidden = !show;
    if (show) {
        document.getElementById('scores-grid').hidden = true;
    }
}

export function renderGrid(scores, actions) {
    const grid = document.getElementById('scores-grid');
    grid.innerHTML = '';
    
    // Update score count
    const countEl = document.getElementById('score-count');
    if (countEl) {
        if (!scores || scores.length === 0) {
            countEl.textContent = '';
        } else {
            const label = scores.length === 1 ? 'score' : 'scores';
            countEl.textContent = `${scores.length} ${label}`;
        }
    }
    
    if (!scores || scores.length === 0) {
        showEmpty(true);
        return;
    }
    
    showEmpty(false);
    
    scores.forEach((score, index) => {
        const card = document.createElement('div');
        card.className = 'score-card';
        card.style.setProperty('--card-index', index);
        
        // Thumbnail
        let thumbHtml = '';
        if (score.has_thumbnail) {
            const url = getThumbnailUrl(score.id);
            thumbHtml = `<img src="${url}" alt="Thumbnail" loading="lazy">`;
        } else {
            thumbHtml = `<div class="card-thumbnail-placeholder">♪</div>`;
        }
        
        // Badges
        let typeBadge = score.type ? `<span class="badge badge-type">${escapeHtml(score.type)}</span>` : '';
        let periodBadge = score.period ? `<span class="badge badge-period">${escapeHtml(score.period)}</span>` : '';
        let yearBadge = score.year ? `<span class="badge badge-year">${escapeHtml(score.year)}</span>` : '';
        let catalogBadge = formatCatalog(score) ? `<span class="badge badge-catalog">${escapeHtml(formatCatalog(score))}</span>` : '';
        
        let instHtml = '';
        if (score.instrumentation && score.instrumentation.instruments) {
            instHtml = score.instrumentation.instruments
                .map(i => `<span class="badge badge-instrument">${escapeHtml(i)}</span>`)
                .join('');
        }

        const playlistHtml = (score.playlists || [])
            .slice(0, 3)
            .map(p => `<span class="badge badge-playlist">${escapeHtml(p)}</span>`)
            .join('');
        
        // File badges
        const fileExts = new Set(score.files.map(f => f.ext.replace('.', '')));
        const fileBadges = Array.from(fileExts)
            .map(ext => `<span class="badge badge-${ext}">${ext.toUpperCase()}</span>`)
            .join('');
        
        card.innerHTML = `
            <div class="card-hover-overlay"><span>View details →</span></div>
            <div class="card-thumbnail">${thumbHtml}</div>
            <div class="card-content">
                <div class="card-title truncate" title="${escapeHtml(score.title)}">${escapeHtml(score.title)}</div>
                <div class="card-composer truncate" title="${escapeHtml(score.composer || '')}">${escapeHtml(score.composer || 'Unknown Composer')}</div>
                <div class="card-badges-container">
                    ${(typeBadge || periodBadge || yearBadge || catalogBadge) ? `<div class="card-badges">${typeBadge}${periodBadge}${yearBadge}${catalogBadge}</div>` : ''}${(instHtml) ? `<div class="card-badges">${instHtml}</div>` : ''}${(playlistHtml) ? `<div class="card-badges">${playlistHtml}</div>` : ''}
                </div>
                <div class="card-files">${fileBadges}</div>
            </div>
        `;
        
        // Click handler to open detail modal
        card.addEventListener('click', (e) => {
            renderDetailModal(score, actions);
        });
        
        // Context menu
        card.addEventListener('contextmenu', (e) => {
            e.preventDefault();
            showContextMenu(e, score, actions);
        });
        
        grid.appendChild(card);
    });
}

export function renderDetailModal(score, actions) {
    const modal = document.getElementById('detail-modal');
    const body = document.getElementById('detail-body');
    const title = document.getElementById('detail-title');
    
    title.textContent = score.title;

    const details = score.details || {};
    const metaRows = [
        ['Composer', score.composer],
        ['Type', score.type],
        ['Period', score.period],
        ['Year', score.year],
        ['Date', score.date],
        ['Catalog', formatCatalog(score)],
        ['Opus / Alt.', score.opus],
        ['Movements', score.number_of_movements],
        ['Playlists', (score.playlists || []).join(', ')],
        ['Key', details.key],
        ['Dedication', details.dedication],
        ['Links', details.links || details.publisher],
        ['Notes', details.notes],
    ].filter(([, value]) => value !== undefined && value !== null && value !== '');

    const metaHtml = metaRows.length ? `
        <div class="detail-meta">
            ${metaRows.map(([label, value]) => {
                let displayValue = escapeHtml(value);
                if (label === 'Links' && value) {
                    const urlPattern = /(https?:\/\/[^\s,]+)/g;
                    displayValue = displayValue.replace(urlPattern, '<a href="$1" target="_blank" rel="noopener noreferrer" style="color: var(--accent); text-decoration: underline;">$1</a>');
                }
                return `
                <div class="detail-meta-row">
                    <span>${escapeHtml(label)}</span>
                    <strong>${displayValue}</strong>
                </div>
                `;
            }).join('')}
        </div>
    ` : '';

    // Get unique editions
    const allEditions = [...new Set(score.files.map(f => f.edition).filter(Boolean))];
    let selectedEdition = allEditions.length > 0 ? allEditions[0] : null;

    function renderFilesSection() {
        const editionFiles = score.files.filter(f => {
            if (!selectedEdition) return true; // Show all if no edition selected or none exist
            // Show files matching the selected edition, or general files with no edition
            return f.edition === selectedEdition || !f.edition;
        });

        const movementsHtml = (score.movements || []).length ? `
            <div class="detail-section">
                <h3>Movements</h3>
                <ol class="movement-detail-list">
                    ${(score.movements || []).map(m => `
                        <li>
                            <span>${escapeHtml(m.title || `Movement ${m.number || ''}`)}</span>
                            <small>${escapeHtml([m.tempo, m.key].filter(Boolean).join(' · '))}</small>
                        </li>
                    `).join('')}
                </ol>
            </div>
        ` : '';

        const filesHtml = editionFiles.length ? `
            <div class="file-list-detail">
                <div class="detail-section-subtitle" style="font-weight: 600; font-size: 0.85rem; text-transform: uppercase; color: var(--accent); margin: var(--space-sm) 0 var(--space-2xs) 0; letter-spacing: 0.5px;">
                    📂 Files ${selectedEdition ? `(${escapeHtml(selectedEdition)})` : ''}
                </div>
                ${editionFiles.map(file => {
                    const isPdf = file.ext === '.pdf';
                    const isAudio = isAudioFile(file.ext || file.name);
                    const pt = file.label || (isAudio ? 'Audio' : 'Full Score');
                    const mv = file.movement || '';
                    const roleText = mv ? `${pt} • ${mv}` : pt;
                    
                    return `
                        <div class="file-row">
                            <div class="file-info">
                                <span class="badge badge-${file.ext.replace('.','')}">${file.ext.replace('.','').toUpperCase()}</span>
                                <span class="file-name truncate" title="${escapeHtml(file.name)}">${escapeHtml(file.name)}</span>
                                <span class="badge file-role">${escapeHtml(roleText)}</span>
                            </div>
                            <div class="file-actions">
                                ${isPdf ? `<button class="btn-ghost btn-sm action-view" data-path="${escapeHtml(file.path)}" data-filename="${escapeHtml(file.name)}">View</button>
                                <button class="btn-ghost btn-sm action-compress" data-filename="${escapeHtml(file.name)}" title="Optimize & Compress PDF file size">⚡ Compress</button>
                                <button class="btn-ghost btn-sm action-share" data-path="${escapeHtml(file.path)}" data-filename="${escapeHtml(file.name)}">Share</button>` : ''}
                                ${!isAudio ? `<button class="btn-ghost btn-sm action-open" data-path="${escapeHtml(file.path)}">Open</button>` : ''}
                            </div>
                        </div>
                    `;
                }).join('')}
            </div>
        ` : '<p style="color:var(--text-muted); font-size: 0.9rem;">No files found.</p>';

        return movementsHtml + filesHtml;
    }

    let editionSelectorHtml = '';
    if (allEditions.length > 0) {
        editionSelectorHtml = `
            <div class="edition-selector-container" style="margin-bottom: var(--space-md); display: flex; align-items: center; gap: var(--space-sm); background: var(--bg-overlay); padding: var(--space-sm); border-radius: var(--radius-md); border: 1px solid var(--border-color);">
                <label for="edition-select" style="font-weight: 600; font-size: 0.9rem; color: var(--text-main); white-space: nowrap;">Select Edition:</label>
                <select id="edition-select" class="form-input" style="flex: 1; min-width: 0;">
                    ${allEditions.map(ed => `<option value="${escapeHtml(ed)}" ${ed === selectedEdition ? 'selected' : ''}>${escapeHtml(ed)}</option>`).join('')}
                    <option value="" ${!selectedEdition ? 'selected' : ''}>All Editions (Show Everything)</option>
                </select>
            </div>
        `;
    }

    const renderBody = () => {
        body.innerHTML = `
            ${metaHtml}
            ${editionSelectorHtml}
            <div id="dynamic-files-container">
                ${renderFilesSection()}
            </div>
            <div class="detail-actions">
                <button class="btn-primary action-practice">Start Practice</button>
                <button class="btn-danger action-delete">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                        <polyline points="3 6 5 6 21 6"></polyline>
                        <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path>
                    </svg>
                    Delete Score
                </button>
                <button class="btn-edit action-edit">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                        <path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"></path>
                        <path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"></path>
                    </svg>
                    Edit Score
                </button>
            </div>
        `;

        const editionSelect = body.querySelector('#edition-select');
        if (editionSelect) {
            editionSelect.addEventListener('change', (e) => {
                selectedEdition = e.target.value || null;
                const container = body.querySelector('#dynamic-files-container');
                container.innerHTML = renderFilesSection();
                wireFileActions(container);
            });
        }

        wireFileActions(body);

        body.querySelector('.action-practice').addEventListener('click', () => {
            modal.hidden = true;
            actions.startPractice?.(score);
        });
        
        body.querySelector('.action-edit').addEventListener('click', () => {
            modal.hidden = true;
            actions.editScore(score);
        });
        
        body.querySelector('.action-delete').addEventListener('click', async () => {
            const confirmed = await showConfirmDialog(
                'Delete Score',
                `Are you sure you want to delete "${score.title}"? This will delete the folder and all its contents.`
            );
            if (confirmed) {
                modal.hidden = true;
                actions.deleteScore(score.id);
            }
        });
    };

    const wireFileActions = (container) => {
        container.querySelectorAll('.action-view').forEach(btn => {
            btn.addEventListener('click', () => {
                modal.hidden = true;
                actions.openViewer(btn.dataset.path, btn.dataset.filename, score.files, score);
            });
        });

        container.querySelectorAll('.action-share').forEach(btn => {
            btn.addEventListener('click', () => {
                if (actions.sharePdf) {
                    actions.sharePdf({
                        score,
                        filePath: btn.dataset.path,
                        filename: btn.dataset.filename,
                        scoreFiles: score.files
                    });
                }
            });
        });

        container.querySelectorAll('.action-compress').forEach(btn => {
            btn.addEventListener('click', async () => {
                const filename = btn.dataset.filename;
                const origText = btn.textContent;
                btn.disabled = true;
                btn.textContent = '⚡ Optimizing...';
                try {
                    await compressScoreFile(score.id, filename);
                } catch (_) {
                    // Feedback handled in compressScoreFile
                } finally {
                    btn.disabled = false;
                    btn.textContent = origText;
                }
            });
        });
        
        container.querySelectorAll('.action-open').forEach(btn => {
            btn.addEventListener('click', () => {
                actions.openNative(btn.dataset.path);
            });
        });
    };

    renderBody();
    modal.hidden = false;
    
    document.getElementById('detail-close').onclick = () => {
        modal.hidden = true;
    };
}

// --- Custom Confirm Dialog ---

function showConfirmDialog(title, message) {
    return new Promise((resolve) => {
        const overlay = document.getElementById('confirm-overlay');
        const titleEl = document.getElementById('confirm-title');
        const messageEl = document.getElementById('confirm-message');
        const cancelBtn = document.getElementById('confirm-cancel');
        const deleteBtn = document.getElementById('confirm-delete');

        titleEl.textContent = title;
        messageEl.textContent = message;
        overlay.hidden = false;

        function cleanup(result) {
            overlay.hidden = true;
            cancelBtn.removeEventListener('click', onCancel);
            deleteBtn.removeEventListener('click', onDelete);
            overlay.removeEventListener('click', onOverlayClick);
            resolve(result);
        }

        function onCancel() { cleanup(false); }
        function onDelete() { cleanup(true); }
        function onOverlayClick(e) {
            if (e.target === overlay) cleanup(false);
        }

        cancelBtn.addEventListener('click', onCancel);
        deleteBtn.addEventListener('click', onDelete);
        overlay.addEventListener('click', onOverlayClick);
    });
}

// Make it available globally for playlist.js
window.showConfirmDialog = showConfirmDialog;

let currentCtxMenu = null;

function showContextMenu(e, score, actions) {
    const menu = document.getElementById('context-menu');
    if (!menu) return;
    
    menu.hidden = false;
    
    // Position menu
    let x = e.clientX;
    let y = e.clientY;
    
    // Adjust if goes off screen
    if (x + menu.offsetWidth > window.innerWidth) x -= menu.offsetWidth;
    if (y + menu.offsetHeight > window.innerHeight) y -= menu.offsetHeight;
    
    menu.style.left = `${x}px`;
    menu.style.top = `${y}px`;
    
    // Wire actions
    const playBtn = document.getElementById('ctx-play');
    const shareBtn = document.getElementById('ctx-share');
    const editBtn = document.getElementById('ctx-edit');
    const playlistBtn = document.getElementById('ctx-playlist');
    const deleteBtn = document.getElementById('ctx-delete');
    
    const cleanup = () => menu.hidden = true;
    
    playBtn.onclick = () => { cleanup(); renderDetailModal(score, actions); };

    const pdfFiles = (score.files || []).filter(f => (f.ext || '').toLowerCase() === '.pdf' || (f.name || '').toLowerCase().endsWith('.pdf'));
    if (shareBtn) {
        if (pdfFiles.length > 0) {
            shareBtn.hidden = false;
            shareBtn.onclick = () => {
                cleanup();
                if (actions.sharePdf) {
                    actions.sharePdf({
                        score,
                        filePath: pdfFiles[0].path,
                        filename: pdfFiles[0].name,
                        scoreFiles: score.files
                    });
                }
            };
        } else {
            shareBtn.hidden = true;
        }
    }

    editBtn.onclick = () => { cleanup(); actions.editScore(score); };
    playlistBtn.onclick = () => { cleanup(); actions.editScore(score); };
    deleteBtn.onclick = async () => {
        cleanup();
        const confirmed = await showConfirmDialog(
            'Delete Score',
            `Are you sure you want to delete "${score.title}"?`
        );
        if (confirmed) actions.deleteScore(score.id);
    };
    
    currentCtxMenu = menu;
}

document.addEventListener('click', (e) => {
    if (currentCtxMenu && !currentCtxMenu.contains(e.target)) {
        currentCtxMenu.hidden = true;
    }
});

function escapeHtml(unsafe) {
    if (!unsafe) return '';
    return String(unsafe)
         .replace(/&/g, "&amp;")
         .replace(/</g, "&lt;")
         .replace(/>/g, "&gt;")
         .replace(/"/g, "&quot;")
         .replace(/'/g, "&#039;");
}

function formatCatalog(score) {
    const catalog = score.catalog;
    // 1. If catalog is a structured object
    if (catalog && typeof catalog === 'object' && (catalog.label || catalog.number)) {
        return [catalog.label, catalog.number].filter(Boolean).join(' ');
    }
    
    // 2. If catalog is a string and opus exists
    if (catalog && typeof catalog === 'string' && score.opus) {
        if (score.opus.toLowerCase().includes(catalog.toLowerCase())) {
            return score.opus;
        }
        return `${catalog} ${score.opus}`;
    }
    
    // 3. Fallback to just opus
    const opus = score.opus || '';
    if (opus) {
        if (/^\d/.test(opus)) {
            return `Op. ${opus}`;
        }
        return opus;
    }
    
    // 4. Fallback to just catalog string if no opus
    if (catalog && typeof catalog === 'string') {
        return catalog;
    }
    
    return '';
}

export function renderPlaylistFolders(playlists, onFolderClick) {
    const container = document.getElementById('folders-grid');
    if (!container) return;
    container.innerHTML = '';

    playlists.forEach(pl => {
        const card = document.createElement('div');
        card.className = 'folder-card';
        card.innerHTML = `
            <div class="folder-icon">📁</div>
            <div class="folder-info">
                <div class="folder-name" title="${escapeHtml(pl.name)}">${escapeHtml(pl.name)}</div>
                <div class="folder-count">${pl.count} ${pl.count === 1 ? 'score' : 'scores'}</div>
            </div>
        `;
        card.addEventListener('click', () => {
            if (onFolderClick) onFolderClick(pl.name);
        });
        container.appendChild(card);
    });
}

