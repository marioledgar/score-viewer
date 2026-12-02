// form.js
import { fetchSuggestions, fetchPlaylists, ALL_SUPPORTED_EXTENSIONS, isAudioFile } from './api.js';
import { searchComposerAndWorks, parseWorkTitle } from './openopus.js';

let suggestions = {};
let currentScoreId = null;
let onSaveCallback = null;
let filesToUpload = []; // Array of File objects
let existingFiles = []; // Used for edits
let movementFileInputs = {}; // { movementIndex: File }

export async function initForm(onSave) {
    onSaveCallback = onSave;
    
    // Wire UI
    document.getElementById('form-close').addEventListener('click', closeForm);
    document.getElementById('form-cancel').addEventListener('click', closeForm);
    
    // Auto-fill wiring
    document.getElementById('autofill-close').addEventListener('click', () => {
        document.getElementById('autofill-modal').hidden = true;
    });

    document.getElementById('autofill-btn').addEventListener('click', async () => {
        const composer = document.getElementById('input-composer').value.trim();
        const title = document.getElementById('input-title').value.trim();
        
        if (!composer || !title) {
            import('./api.js').then(m => m.showToast('Please enter both Composer and Title to auto-fill', 'info'));
            return;
        }
        
        document.getElementById('autofill-modal').hidden = false;
        document.getElementById('autofill-status').textContent = 'Searching OpenOpus database...';
        document.getElementById('autofill-results').innerHTML = '';
        
        try {
            const { composer: compData, works } = await searchComposerAndWorks(composer, title);
            
            document.getElementById('autofill-status').textContent = `Found ${works.length} works for ${compData.name}.`;
            
            const resultsHtml = works.map(w => `
                <div class="autofill-result-item" data-id="${w.id}" data-title="${escapeAttr(w.title)}" style="padding: 12px; border-bottom: 1px solid hsla(0, 0%, 50%, 0.1); cursor: pointer; transition: background 0.2s;">
                    <div style="font-weight: 600;">${escapeAttr(w.title)}</div>
                    ${w.subtitle ? `<div style="font-size: 0.85rem; color: var(--text-muted);">${escapeAttr(w.subtitle)}</div>` : ''}
                    <div style="font-size: 0.8rem; color: var(--text-muted); margin-top: 4px;">${escapeAttr(compData.complete_name)} • ${escapeAttr(compData.epoch || '')}</div>
                </div>
            `).join('');
            
            document.getElementById('autofill-results').innerHTML = resultsHtml;
            
            // Inline hover styles
            document.querySelectorAll('.autofill-result-item').forEach(item => {
                item.addEventListener('mouseenter', () => item.style.backgroundColor = 'var(--bg-hover)');
                item.addEventListener('mouseleave', () => item.style.backgroundColor = 'transparent');
                
                item.addEventListener('click', () => {
                    const workTitle = item.dataset.title;
                    const parsed = parseWorkTitle(workTitle);
                    
                    document.getElementById('input-composer').value = compData.complete_name || compData.name;
                    if (compData.epoch) document.getElementById('input-period').value = compData.epoch;
                    
                    document.getElementById('input-title').value = parsed.title || workTitle;
                    if (parsed.type) document.getElementById('input-type').value = parsed.type;
                    
                    document.getElementById('more-fields').open = true;
                    
                    if (parsed.key) document.getElementById('input-key').value = parsed.key;
                    if (parsed.catalog_label) document.getElementById('input-catalog-label').value = parsed.catalog_label;
                    if (parsed.catalog_number) document.getElementById('input-catalog-number').value = parsed.catalog_number;
                    if (parsed.subtitle) {
                        const currentNotes = document.getElementById('input-notes').value;
                        document.getElementById('input-notes').value = currentNotes ? currentNotes + '\\n' + workTitle : workTitle;
                    }
                    
                    document.getElementById('autofill-modal').hidden = true;
                    import('./api.js').then(m => m.showToast('Metadata auto-filled', 'success'));
                });
            });
            
        } catch (err) {
            document.getElementById('autofill-status').textContent = err.message;
        }
    });
    
    // Category selection
    document.querySelectorAll('.category-option').forEach(btn => {
        btn.addEventListener('click', (e) => {
            document.querySelectorAll('.category-option').forEach(b => b.classList.remove('selected'));
            btn.classList.add('selected');
            document.getElementById('instruments-group').hidden = false;
        });
    });
    
    // Instrument tag picker
    const instInput = document.getElementById('input-instrument');
    instInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
            const dropdown = document.getElementById('instrument-suggestions');
            if (!dropdown.hidden && dropdown.children.length > 0) {
                // Let the autocomplete keydown handler process it
                return;
            }
            e.preventDefault();
            addInstrumentTag(instInput.value);
            instInput.value = '';
        }
    });
    
    // File upload zone
    const zone = document.getElementById('upload-zone');
    const fileInput = document.getElementById('file-input');
    
    document.getElementById('upload-browse-btn').addEventListener('click', () => fileInput.click());
    
    zone.addEventListener('dragover', (e) => {
        e.preventDefault();
        zone.classList.add('dragover');
    });
    zone.addEventListener('dragleave', () => zone.classList.remove('dragover'));
    zone.addEventListener('drop', (e) => {
        e.preventDefault();
        zone.classList.remove('dragover');
        handleFilesSelected(e.dataTransfer.files);
    });
    fileInput.addEventListener('change', (e) => {
        handleFilesSelected(e.target.files);
    });
    
    // Submit
    document.getElementById('score-form').addEventListener('submit', handleSubmit);
    document.getElementById('add-movement-btn').addEventListener('click', () => addMovementRow());
    
    // Load suggestions
    try {
        suggestions = await fetchSuggestions();
        setupAutocomplete('input-composer', 'composer-suggestions', suggestions.used_composers || []);
        setupAutocomplete('input-type', 'type-suggestions', [...new Set([...suggestions.types, ...suggestions.used_types])]);
        setupAutocomplete('input-period', 'period-suggestions', [...new Set([...suggestions.periods, ...suggestions.used_periods])]);
        setupAutocomplete('input-instrument', 'instrument-suggestions', [...new Set([...suggestions.instruments, ...suggestions.used_instruments])]);
        setupAutocomplete('input-catalog-label', 'catalog-label-suggestions', suggestions.catalog_labels || []);
        [
            ['input-title', suggestions.used_titles],
            ['input-year', suggestions.used_years],
            ['input-date', suggestions.used_dates],
            ['input-catalog-number', suggestions.used_catalog_numbers],
            ['input-key', suggestions.used_keys],
            ['input-dedication', suggestions.used_dedications],
            ['input-links', suggestions.used_links],
            ['input-notes', suggestions.used_notes]
        ].forEach(([id, values]) => attachTextSuggestions(document.getElementById(id), values));
    } catch (e) {
        console.error("Failed to load suggestions", e);
    }

    // Inline playlist creation inside form
    const newPlayBtn = document.getElementById('form-new-playlist-btn');
    const newPlayInput = document.getElementById('form-new-playlist-input');
    
    if (newPlayBtn && newPlayInput) {
        const handleCreateInline = async () => {
            const name = newPlayInput.value.trim();
            if (!name) return;
            
            try {
                const { createPlaylist } = await import('./api.js');
                await createPlaylist(name);
                
                // Collect currently checked playlists
                const currentChecked = collectPlaylists();
                // Add the new one if it's not already there
                if (!currentChecked.includes(name)) {
                    currentChecked.push(name);
                }
                
                // Clear input
                newPlayInput.value = '';
                
                // Rerender checklist with the new playlist checked
                await renderPlaylistChecklist(currentChecked);
                
                // Refresh main page's playlist lists (sidebar + grid)
                const { refreshPlaylists } = await import('./playlist.js');
                await refreshPlaylists();
                
            } catch (err) {
                console.error("Failed to create inline playlist:", err);
            }
        };
        
        newPlayBtn.addEventListener('click', handleCreateInline);
        newPlayInput.addEventListener('keydown', (e) => {
            if (e.key === 'Enter') {
                e.preventDefault();
                handleCreateInline();
            }
        });
    }
}

async function renderPlaylistChecklist(selectedPlaylists = []) {
    const container = document.getElementById('playlist-checklist');
    if (!container) return;
    container.innerHTML = '';
    
    try {
        const playlists = await fetchPlaylists();
        if (!playlists || playlists.length === 0) {
            container.innerHTML = '<div style="font-size:0.85rem;color:var(--text-muted);padding:4px;">No playlists created yet. Create one in the sidebar!</div>';
            return;
        }
        
        playlists.forEach(pl => {
            const isChecked = selectedPlaylists.includes(pl.name);
            const item = document.createElement('div');
            item.className = 'playlist-checklist-item';
            
            const checkbox = document.createElement('input');
            checkbox.type = 'checkbox';
            checkbox.className = 'playlist-checklist-checkbox';
            checkbox.id = `chk-playlist-${pl.name.replace(/\s+/g, '-')}`;
            checkbox.value = pl.name;
            checkbox.checked = isChecked;
            
            const label = document.createElement('label');
            label.className = 'playlist-checklist-label';
            label.htmlFor = checkbox.id;
            label.textContent = pl.name;
            
            item.appendChild(checkbox);
            item.appendChild(label);
            
            // Allow clicking the item container to toggle
            item.addEventListener('click', (e) => {
                if (e.target !== checkbox && e.target !== label) {
                    checkbox.checked = !checkbox.checked;
                }
            });
            
            container.appendChild(item);
        });
    } catch (e) {
        console.error("Failed to render playlist checklist:", e);
        container.innerHTML = '<div style="font-size:0.85rem;color:var(--text-muted);padding:4px;">Error loading playlists.</div>';
    }
}

export function openNewForm() {
    currentScoreId = null;
    document.getElementById('form-title').textContent = 'New Score';
    document.getElementById('form-submit').textContent = 'Create Score';
    
    document.getElementById('score-form').reset();
    document.getElementById('more-fields').open = false;
    document.querySelectorAll('.category-option').forEach(b => b.classList.remove('selected'));
    document.getElementById('instruments-group').hidden = true;
    document.getElementById('instrument-tags').innerHTML = '';
    document.getElementById('movement-list').innerHTML = '';
    
    filesToUpload = [];
    existingFiles = [];
    movementFileInputs = {};
    renderFileList();
    
    renderPlaylistChecklist([]);
    
    document.getElementById('form-modal').hidden = false;
    document.getElementById('input-title').focus();
}

export function openEditForm(score) {
    currentScoreId = score.id;
    document.getElementById('form-title').textContent = 'Edit Score';
    document.getElementById('form-submit').textContent = 'Save Changes';
    
    document.getElementById('input-title').value = score.title || '';
    document.getElementById('input-composer').value = score.composer || '';
    document.getElementById('input-type').value = score.type || '';
    document.getElementById('input-period').value = score.period || '';
    document.getElementById('input-year').value = score.year || '';
    document.getElementById('input-date').value = score.date || '';
    let catLabel = '';
    let catNumber = '';
    if (score.catalog) {
        if (typeof score.catalog === 'object') {
            catLabel = score.catalog.label || '';
            catNumber = score.catalog.number || '';
        } else if (typeof score.catalog === 'string') {
            catLabel = score.catalog;
            catNumber = score.opus || '';
        }
    } else {
        catNumber = score.opus || '';
    }
    document.getElementById('input-catalog-label').value = catLabel;
    document.getElementById('input-catalog-number').value = catNumber;
    document.getElementById('input-number-movements').value = score.number_of_movements || '';
    renderPlaylistChecklist(score.playlists || []);

    const details = score.details || {};
    document.getElementById('input-key').value = details.key || '';
    document.getElementById('input-dedication').value = details.dedication || '';
    document.getElementById('input-links').value = details.links || details.publisher || '';
    document.getElementById('input-notes').value = details.notes || '';
    document.getElementById('movement-list').innerHTML = '';
    (score.movements || []).forEach(addMovementRow);
    document.getElementById('more-fields').open = hasMoreFieldValues(score);
    
    document.querySelectorAll('.category-option').forEach(b => b.classList.remove('selected'));
    document.getElementById('instrument-tags').innerHTML = '';
    
    if (score.instrumentation) {
        if (score.instrumentation.category) {
            const btn = document.querySelector(`.category-option[data-category="${score.instrumentation.category}"]`);
            if (btn) btn.classList.add('selected');
            document.getElementById('instruments-group').hidden = false;
        }
        if (score.instrumentation.instruments) {
            score.instrumentation.instruments.forEach(addInstrumentTag);
        }
    }
    
    filesToUpload = [];
    existingFiles = score.files ? JSON.parse(JSON.stringify(score.files)) : [];
    renderFileList();
    
    document.getElementById('form-modal').hidden = false;
}

// --- Extended Metadata ---

function addMovementRow(movement = {}) {
    const list = document.getElementById('movement-list');
    const index = list.children.length;
    const row = document.createElement('div');
    row.className = 'movement-row';
    row.dataset.movementIndex = index;

    row.innerHTML = `
        <input class="form-input movement-number" type="number" min="1" step="1" placeholder="#" value="${movement.number || ''}">
        <input class="form-input movement-title" type="text" placeholder="Movement title" value="${escapeAttr(movement.title || '')}">
        <input class="form-input movement-tempo" type="text" placeholder="Tempo" value="${escapeAttr(movement.tempo || '')}">
        <input class="form-input movement-key" type="text" placeholder="Key" value="${escapeAttr(movement.key || '')}">
        <button type="button" class="btn-icon tag-remove" title="Remove movement">&times;</button>
    `;

    row.querySelector('.tag-remove').addEventListener('click', () => {
        row.remove();
        reindexMovementRows();
    });

    attachTextSuggestions(row.querySelector('.movement-title'), suggestions.used_movement_titles);
    attachTextSuggestions(row.querySelector('.movement-tempo'), suggestions.used_movement_tempos);
    attachTextSuggestions(row.querySelector('.movement-key'), suggestions.used_movement_keys);

    list.appendChild(row);
}

function reindexMovementRows() {
    const rows = document.querySelectorAll('.movement-row');
    rows.forEach((row, newIdx) => {
        row.dataset.movementIndex = newIdx;
    });
}

function collectMovements() {
    return Array.from(document.querySelectorAll('.movement-row'))
        .map(row => ({
            number: row.querySelector('.movement-number').value,
            title: row.querySelector('.movement-title').value.trim(),
            tempo: row.querySelector('.movement-tempo').value.trim(),
            key: row.querySelector('.movement-key').value.trim()
        }))
        .filter(m => m.number || m.title || m.tempo || m.key);
}

function collectPlaylists() {
    const checkboxes = document.querySelectorAll('.playlist-checklist-checkbox');
    return Array.from(checkboxes)
        .filter(cb => cb.checked)
        .map(cb => cb.value);
}

function collectDetails() {
    const details = {
        key: document.getElementById('input-key').value.trim(),
        dedication: document.getElementById('input-dedication').value.trim(),
        links: document.getElementById('input-links').value.trim(),
        notes: document.getElementById('input-notes').value.trim()
    };
    return Object.fromEntries(Object.entries(details).filter(([, value]) => value));
}

function collectCatalog() {
    const label = document.getElementById('input-catalog-label').value.trim();
    const number = document.getElementById('input-catalog-number').value.trim();
    return (label || number) ? { label, number } : null;
}

function hasMoreFieldValues(score) {
    const details = score.details || {};
    return Boolean(
        score.date ||
        score.opus ||
        score.catalog?.label ||
        score.catalog?.number ||
        score.number_of_movements ||
        (score.movements || []).length ||
        (score.playlists || []).length ||
        Object.keys(details).length
    );
}

export function closeForm() {
    document.getElementById('form-modal').hidden = true;
}

export function isFormOpen() {
    return !document.getElementById('form-modal').hidden;
}

// --- File Handling ---

function handleFilesSelected(files) {
    Array.from(files).forEach(file => {
        const ext = '.' + file.name.split('.').pop().toLowerCase();
        // Basic extension check
        if (ALL_SUPPORTED_EXTENSIONS.includes(ext)) {
            // Check if already in list
            if (!filesToUpload.find(f => f.name === file.name) && !existingFiles.find(f => f.name === file.name)) {
                filesToUpload.push(file);
            }
        }
    });
    renderFileList();
}

function renderFileList() {
    const list = document.getElementById('file-list');
    list.innerHTML = '';
    
    // Render existing (for edit mode)
    existingFiles.forEach((f, idx) => {
        list.appendChild(createFileRow(f, idx, true));
    });
    
    // Render new uploads
    filesToUpload.forEach((f, idx) => {
        list.appendChild(createFileRow(f, idx, false));
    });
}

function createFileRow(file, index, isExisting) {
    const row = document.createElement('div');
    row.className = 'upload-file-row';
    
    // Convert old movement_index to movement string for backwards compatibility when editing
    let initialMovement = file.movement || '';
    if (!initialMovement && file.movement_index !== undefined && file.movement_index !== null) {
        initialMovement = `Mvt. ${file.movement_index + 1}`;
    }
    
    const label = file.label || '';
    const movement = initialMovement;
    const edition = file.edition || '';
    const isAudio = isAudioFile(file.name);
    const labelPlaceholder = isAudio ? "Label (e.g. Recording)" : "Part (e.g. Full Score)";
    
    row.innerHTML = `
        <div class="upload-file-name truncate" title="${file.name}">${file.name} ${isExisting ? '(Existing)' : ''}</div>
        <input type="text" class="upload-file-label" placeholder="${labelPlaceholder}" value="${label}" style="width: 140px;">
        <input type="text" class="upload-file-movement" placeholder="Mvt (e.g. 1)" value="${movement}" style="width: 90px;">
        <input type="text" class="upload-file-edition" placeholder="Edition (e.g. Henle)" value="${edition}" style="width: 130px;">
        <button type="button" class="btn-icon tag-remove" title="Remove">&times;</button>
    `;
    
    const labelInput = row.querySelector('.upload-file-label');
    const mvtInput = row.querySelector('.upload-file-movement');
    const editionInput = row.querySelector('.upload-file-edition');

    attachTextSuggestions(labelInput, suggestions.used_part_labels);
    attachTextSuggestions(mvtInput, suggestions.used_file_movements);
    attachTextSuggestions(editionInput, suggestions.used_editions);
    
    labelInput.addEventListener('input', (e) => {
        if (isExisting) {
            existingFiles[index].label = e.target.value;
        } else {
            filesToUpload[index].label = e.target.value;
        }
    });
    
    mvtInput.addEventListener('input', (e) => {
        if (isExisting) {
            existingFiles[index].movement = e.target.value;
        } else {
            filesToUpload[index].movement = e.target.value;
        }
    });
    
    editionInput.addEventListener('input', (e) => {
        if (isExisting) {
            existingFiles[index].edition = e.target.value;
        } else {
            filesToUpload[index].edition = e.target.value;
        }
    });
    
    row.querySelector('.tag-remove').addEventListener('click', () => {
        if (isExisting) {
            existingFiles.splice(index, 1);
        } else {
            filesToUpload.splice(index, 1);
        }
        renderFileList();
    });
    
    return row;
}


// --- Instrument Tags ---

function addInstrumentTag(name) {
    name = name.trim();
    if (!name) return;
    
    const container = document.getElementById('instrument-tags');
    // Check duplicate
    if (Array.from(container.children).some(el => el.dataset.val === name)) return;
    
    const tag = document.createElement('div');
    tag.className = 'tag-pill';
    tag.dataset.val = name;
    tag.innerHTML = `${name}<button type="button" class="tag-remove">&times;</button>`;
    tag.querySelector('.tag-remove').addEventListener('click', () => tag.remove());
    container.appendChild(tag);
}


// --- Autocomplete ---

let datalistCounter = 0;

function attachTextSuggestions(input, values = []) {
    if (!input || !Array.isArray(values) || values.length === 0) return;
    const listId = `text-suggestions-${++datalistCounter}`;
    const datalist = document.createElement('datalist');
    datalist.id = listId;
    [...new Set(values.map(value => String(value).trim()).filter(Boolean))].forEach(value => {
        const option = document.createElement('option');
        option.value = value;
        datalist.appendChild(option);
    });
    input.setAttribute('list', listId);
    input.insertAdjacentElement('afterend', datalist);
}

function setupAutocomplete(inputId, dropdownId, list) {
    const input = document.getElementById(inputId);
    const dropdown = document.getElementById(dropdownId);
    let activeIndex = -1;
    
    input.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && !dropdown.hidden && dropdown.children.length > 0) {
            e.preventDefault();
            const firstItem = dropdown.children[0];
            firstItem.click();
        }
    });
    
    input.addEventListener('input', () => {
        const val = input.value.toLowerCase();
        dropdown.innerHTML = '';
        if (!val) {
            dropdown.hidden = true;
            return;
        }
        
        const matches = list.filter(item => item.toLowerCase().includes(val)).slice(0, 5);
        if (matches.length === 0) {
            dropdown.hidden = true;
            return;
        }
        
        matches.forEach((match, idx) => {
            const div = document.createElement('div');
            div.className = 'autocomplete-item';
            div.textContent = match;
            div.addEventListener('click', () => {
                input.value = match;
                dropdown.hidden = true;
                if (inputId === 'input-instrument') {
                    addInstrumentTag(match);
                    input.value = '';
                }
            });
            dropdown.appendChild(div);
        });
        
        dropdown.hidden = false;
        activeIndex = -1;
    });
    
    // Hide on blur
    document.addEventListener('click', (e) => {
        if (e.target !== input && e.target !== dropdown) {
            dropdown.hidden = true;
        }
    });
}


// --- Submit ---

async function handleSubmit(e) {
    e.preventDefault();
    
    const title = document.getElementById('input-title').value;
    const composer = document.getElementById('input-composer').value;
    const type = document.getElementById('input-type').value;
    const period = document.getElementById('input-period').value;
    const year = document.getElementById('input-year').value.trim();
    const date = document.getElementById('input-date').value.trim();
    const catalog = collectCatalog();
    const opus = catalog ? catalog.number : '';
    const numberOfMovementsRaw = document.getElementById('input-number-movements').value;
    const number_of_movements = numberOfMovementsRaw ? Number(numberOfMovementsRaw) : null;
    const movements = collectMovements();
    const playlists = collectPlaylists();
    const details = collectDetails();
    
    const catBtn = document.querySelector('.category-option.selected');
    const category = catBtn ? catBtn.dataset.category : '';
    
    const instruments = Array.from(document.getElementById('instrument-tags').children)
                            .map(el => el.dataset.val)
                            .join(',');
                            
    const submitBtn = document.getElementById('form-submit');
    const compressPdf = document.getElementById('form-compress-pdf')?.checked ?? true;
    submitBtn.disabled = true;
    submitBtn.textContent = compressPdf ? 'Optimizing & Saving...' : 'Saving...';
    
    // Collect all files: general uploads
    const allFilesToUpload = [...filesToUpload];
    const allFileRoles = filesToUpload.map(f => {
        const isAudio = isAudioFile(f.name);
        return {
            role: isAudio ? 'audio' : 'score',
            label: f.label || (isAudio ? 'Audio' : ''),
            movement: f.movement || '',
            edition: f.edition || null
        };
    });

    try {
        if (currentScoreId) {
            // Edit mode
            // 1. Update metadata
            const data = {
                title, composer, type, period, year, date, catalog, opus,
                number_of_movements, movements, playlists, details,
                instrumentation: { category, instruments: instruments.split(',').filter(Boolean) },
                files: existingFiles
            };
            const { updateScore, uploadFiles } = await import('./api.js');
            await updateScore(currentScoreId, data);
            
            // 2. If new files, upload them
            if (allFilesToUpload.length > 0) {
                const fd = new FormData();
                fd.append('file_roles', JSON.stringify(allFileRoles));
                fd.append('compress_pdf', compressPdf ? 'true' : 'false');
                allFilesToUpload.forEach(f => fd.append('files', f));
                await uploadFiles(currentScoreId, fd);
            }
        } else {
            // Create mode
            const fd = new FormData();
            fd.append('title', title);
            fd.append('composer', composer);
            fd.append('type', type);
            fd.append('period', period);
            fd.append('year', year);
            fd.append('date', date);
            if (catalog) fd.append('catalog', JSON.stringify(catalog));
            fd.append('opus', opus);
            if (number_of_movements !== null) fd.append('number_of_movements', String(number_of_movements));
            fd.append('movements', JSON.stringify(movements));
            fd.append('playlists', JSON.stringify(playlists));
            fd.append('details', JSON.stringify(details));
            fd.append('instrumentation_category', category);
            fd.append('instruments', instruments);
            
            fd.append('file_roles', JSON.stringify(allFileRoles));
            fd.append('compress_pdf', compressPdf ? 'true' : 'false');
            
            allFilesToUpload.forEach(f => fd.append('files', f));
            
            const { createScore } = await import('./api.js');
            await createScore(fd);
        }
        
        closeForm();
        if (onSaveCallback) onSaveCallback();
        
    } catch (err) {
        console.error(err);
    } finally {
        submitBtn.disabled = false;
        submitBtn.textContent = currentScoreId ? 'Save Changes' : 'Create Score';
    }
}

function escapeAttr(value) {
    return String(value)
        .replace(/&/g, "&amp;")
        .replace(/"/g, "&quot;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;");
}
