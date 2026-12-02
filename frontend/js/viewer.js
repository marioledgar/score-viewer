// viewer.js
import { getFileUrl, openInNativeApp, isAudioFile } from './api.js';
import { openShareModal } from './share.js';

let pdfDoc = null;
let pageNum = 1;
let pageRendering = false;
let pageNumPending = null;
let scale = 1.0;
let canvas, ctx;
let currentScoreFiles = [];
let allScoreFiles = [];
let currentFilePath = '';
let currentFileName = '';
let currentScore = null;

let fileTree = {}; // { edition: { part: { movement: file } } }
let currentSelection = {
    edition: null,
    part: null,
    movement: null
};

export function initViewer() {
    canvas = document.getElementById('viewer-canvas');
    ctx = canvas.getContext('2d');
    
    // Set up PDF.js worker
    if (window.pdfjsLib) {
        window.pdfjsLib.GlobalWorkerOptions.workerSrc = 'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/4.9.124/pdf.worker.min.mjs';
    }
    
    // Wire UI
    document.getElementById('viewer-close').addEventListener('click', closeViewer);
    document.getElementById('viewer-prev').addEventListener('click', onPrevPage);
    document.getElementById('viewer-next').addEventListener('click', onNextPage);
    document.getElementById('viewer-zoom-in').addEventListener('click', () => { scale += 0.25; queueRenderPage(pageNum); });
    document.getElementById('viewer-zoom-out').addEventListener('click', () => { if(scale > 0.5) scale -= 0.25; queueRenderPage(pageNum); });
    
    document.getElementById('viewer-open-native').addEventListener('click', async () => {
        if (!currentFilePath) return;
        const btn = document.getElementById('viewer-open-native');
        if (btn) btn.disabled = true;
        try {
            await openInNativeApp(currentFilePath);
        } finally {
            if (btn) btn.disabled = false;
        }
    });

    const shareBtn = document.getElementById('viewer-share-btn');
    if (shareBtn) {
        shareBtn.addEventListener('click', () => {
            if (!currentFilePath) return;
            openShareModal({
                score: currentScore,
                filePath: currentFilePath,
                filename: currentFileName,
                scoreFiles: allScoreFiles
            });
        });
    }

    const menuBtn = document.getElementById('viewer-open-menu-btn');
    const menu = document.getElementById('viewer-open-menu');
    if (menuBtn && menu) {
        menuBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            const isHidden = menu.hidden;
            menu.hidden = !isHidden;
            menuBtn.setAttribute('aria-expanded', String(isHidden));
        });

        document.addEventListener('click', (e) => {
            if (!menu.hidden && !menu.contains(e.target) && e.target !== menuBtn) {
                menu.hidden = true;
                menuBtn.setAttribute('aria-expanded', 'false');
            }
        });
    }
    
    document.getElementById('viewer-edition-switcher').addEventListener('change', (e) => {
        currentSelection.edition = e.target.value;
        const parts = Object.keys(fileTree[currentSelection.edition] || {});
        if (!parts.includes(currentSelection.part)) {
            currentSelection.part = parts[0];
        }
        const movements = Object.keys(fileTree[currentSelection.edition]?.[currentSelection.part] || {});
        if (!movements.includes(currentSelection.movement)) {
            currentSelection.movement = movements[0];
        }
        updateViewerDropdowns();
        loadFileForCurrentSelection();
    });
    
    document.getElementById('viewer-part-switcher').addEventListener('change', (e) => {
        currentSelection.part = e.target.value;
        const movements = Object.keys(fileTree[currentSelection.edition]?.[currentSelection.part] || {});
        if (!movements.includes(currentSelection.movement)) {
            currentSelection.movement = movements[0];
        }
        updateViewerDropdowns();
        loadFileForCurrentSelection();
    });
    
    document.getElementById('viewer-movement-switcher').addEventListener('change', (e) => {
        currentSelection.movement = e.target.value;
        updateViewerDropdowns();
        loadFileForCurrentSelection();
    });

    // Keyboard navigation and hotkeys
    window.addEventListener('keydown', (e) => {
        if (!isViewerOpen()) return;
        
        switch (e.key) {
            case 'ArrowLeft':
            case 'ArrowUp':
            case 'PageUp':
                onPrevPage();
                e.preventDefault();
                break;
            case 'ArrowRight':
            case 'ArrowDown':
            case 'PageDown':
            case ' ': // Spacebar
                onNextPage();
                e.preventDefault();
                break;
            case '+':
            case '=':
                scale += 0.25;
                queueRenderPage(pageNum);
                e.preventDefault();
                break;
            case '-':
            case '_':
                if (scale > 0.5) {
                    scale -= 0.25;
                    queueRenderPage(pageNum);
                }
                e.preventDefault();
                break;
            case 'o':
            case 'O':
                if (currentFilePath) {
                    const btn = document.getElementById('viewer-open-native');
                    if (btn) btn.disabled = true;
                    openInNativeApp(currentFilePath).finally(() => {
                        if (btn) btn.disabled = false;
                    });
                }
                e.preventDefault();
                break;
            case 'e':
            case 'E':
            case 's':
            case 'S':
                if (currentFilePath && !e.ctrlKey && !e.metaKey && !e.altKey) {
                    e.preventDefault();
                    openShareModal({
                        score: currentScore,
                        filePath: currentFilePath,
                        filename: currentFileName,
                        scoreFiles: allScoreFiles
                    });
                }
                break;
            case 'Escape':
                closeViewer();
                e.preventDefault();
                break;
        }
    });

    // Drag-to-scroll / Panning and Touch gestures functionality
    const container = document.getElementById('viewer-container');
    let isPanning = false;
    let startX, startY;
    let scrollLeft, scrollTop;
    
    // For tap/swipe detection on tablet
    let touchStartX = 0;
    let touchStartY = 0;
    let touchStartTime = 0;

    // Helper to get page coordinates from MouseEvent or TouchEvent
    function getCoords(e) {
        if (e.touches && e.touches.length > 0) {
            return { x: e.touches[0].pageX, y: e.touches[0].pageY };
        }
        if (e.changedTouches && e.changedTouches.length > 0) {
            return { x: e.changedTouches[0].pageX, y: e.changedTouches[0].pageY };
        }
        return { x: e.pageX, y: e.pageY };
    }

    function startPan(e) {
        const canvasWidth = canvas.clientWidth;
        const canvasHeight = canvas.clientHeight;
        
        if (canvasWidth > container.clientWidth || canvasHeight > container.clientHeight) {
            isPanning = true;
            container.style.cursor = 'grabbing';
            const coords = getCoords(e);
            startX = coords.x - container.offsetLeft;
            startY = coords.y - container.offsetTop;
            scrollLeft = container.scrollLeft;
            scrollTop = container.scrollTop;
        }
    }

    function endPan() {
        isPanning = false;
        container.style.cursor = 'default';
    }

    function movePan(e) {
        if (!isPanning) return;
        
        // Prevent browser scrolling/bounce
        e.preventDefault();
        
        const coords = getCoords(e);
        const x = coords.x - container.offsetLeft;
        const y = coords.y - container.offsetTop;
        const walkX = (x - startX) * 1.5;
        const walkY = (y - startY) * 1.5;
        
        container.scrollLeft = scrollLeft - walkX;
        container.scrollTop = scrollTop - walkY;
    }

    // Mouse Listeners
    container.addEventListener('mousedown', startPan);
    container.addEventListener('mouseleave', endPan);
    container.addEventListener('mouseup', endPan);
    container.addEventListener('mousemove', movePan);

    // Touch Listeners (for Tablets)
    container.addEventListener('touchstart', (e) => {
        if (e.touches.length === 1) {
            touchStartX = e.touches[0].pageX;
            touchStartY = e.touches[0].pageY;
            touchStartTime = Date.now();
            startPan(e);
        }
    }, { passive: true });

    container.addEventListener('touchend', (e) => {
        endPan();
        
        if (e.changedTouches.length === 1) {
            const touchEndX = e.changedTouches[0].pageX;
            const touchEndY = e.changedTouches[0].pageY;
            const elapsed = Date.now() - touchStartTime;
            const dx = touchEndX - touchStartX;
            const dy = touchEndY - touchStartY;
            
            const canvasWidth = canvas.clientWidth;
            const isZoomedIn = canvasWidth > container.clientWidth;
            
            // 1. Detect quick tap for page flipping (margins 25% left/right)
            if (elapsed < 300 && Math.abs(dx) < 15 && Math.abs(dy) < 15) {
                const containerWidth = container.clientWidth;
                const clickX = touchEndX - container.getBoundingClientRect().left;
                
                if (clickX < containerWidth * 0.25) {
                    onPrevPage();
                } else if (clickX > containerWidth * 0.75) {
                    onNextPage();
                }
            } 
            // 2. Detect horizontal swipe if NOT zoomed in
            else if (!isZoomedIn && Math.abs(dx) > 50 && Math.abs(dy) < 50) {
                if (dx > 0) {
                    onPrevPage(); // Swipe right -> previous page
                } else {
                    onNextPage(); // Swipe left -> next page
                }
            }
        }
    });

    container.addEventListener('touchcancel', endPan);
    container.addEventListener('touchmove', movePan, { passive: false });
}

function updateViewerDropdowns() {
    const edSelect = document.getElementById('viewer-edition-switcher');
    const ptSelect = document.getElementById('viewer-part-switcher');
    const mvSelect = document.getElementById('viewer-movement-switcher');
    
    const editions = Object.keys(fileTree);
    if (editions.length > 1) {
        edSelect.hidden = false;
        edSelect.innerHTML = editions.map(ed => `<option value="${ed}" ${ed === currentSelection.edition ? 'selected' : ''}>${ed === 'General' ? 'General / Unknown Edition' : ed}</option>`).join('');
    } else {
        edSelect.hidden = true;
    }
    
    const parts = Object.keys(fileTree[currentSelection.edition] || {});
    if (parts.length > 1) {
        ptSelect.hidden = false;
        ptSelect.innerHTML = parts.map(pt => `<option value="${pt}" ${pt === currentSelection.part ? 'selected' : ''}>${pt === 'General' ? 'General / Full Score' : pt}</option>`).join('');
    } else {
        ptSelect.hidden = true;
    }
    
    const movements = Object.keys(fileTree[currentSelection.edition]?.[currentSelection.part] || {});
    if (movements.length > 1) {
        mvSelect.hidden = false;
        mvSelect.innerHTML = movements.map(mv => `<option value="${mv}" ${mv === currentSelection.movement ? 'selected' : ''}>${mv === 'General' ? 'Whole Piece / General' : mv}</option>`).join('');
    } else {
        mvSelect.hidden = true;
    }
}

function loadFileForCurrentSelection() {
    const file = fileTree[currentSelection.edition]?.[currentSelection.part]?.[currentSelection.movement];
    if (file) {
        loadPdf(file.path, file.name);
    }
}

export function openViewer(filePath, filename, scoreFiles, score) {
    if (!window.pdfjsLib) {
        console.error("PDF.js not loaded");
        return;
    }
    
    currentScore = score || null;
    allScoreFiles = scoreFiles || [];
    currentScoreFiles = (scoreFiles || []).filter(f => f.ext === '.pdf');
    fileTree = {};
    let initialFile = null;
    
    currentScoreFiles.forEach(f => {
        if (f.path === filePath) initialFile = f;
        
        const ed = f.edition || 'General';
        const pt = f.label || 'General';
        const mv = f.movement || 'General';
        
        if (!fileTree[ed]) fileTree[ed] = {};
        if (!fileTree[ed][pt]) fileTree[ed][pt] = {};
        fileTree[ed][pt][mv] = f;
    });
    
    if (!initialFile) initialFile = currentScoreFiles[0];
    if (!initialFile) return;
    
    currentSelection.edition = initialFile.edition || 'General';
    currentSelection.part = initialFile.label || 'General';
    currentSelection.movement = initialFile.movement || 'General';
    
    const editionBar = document.getElementById('viewer-edition-bar');
    if (editionBar) editionBar.hidden = true;
    
    document.getElementById('viewer-overlay').hidden = false;
    document.body.style.overflow = 'hidden'; // prevent bg scrolling
    
    scale = 2.0; // Default zoom (high quality from start)
    updateViewerDropdowns();
    loadPdf(initialFile.path, initialFile.name);
}

function loadPdf(filePath, filename) {
    currentFilePath = filePath;
    currentFileName = filename;
    document.getElementById('viewer-filename').textContent = filename;
    updateOpenMenu();
    
    const url = getFileUrl(filePath);
    
    const loadingTask = window.pdfjsLib.getDocument(url);
    loadingTask.promise.then((pdf) => {
        pdfDoc = pdf;
        pageNum = 1;
        renderPage(pageNum);
    }).catch(err => {
        console.error("Error loading PDF", err);
    });
}

function renderPage(num) {
    pageRendering = true;
    
    pdfDoc.getPage(num).then((page) => {
        const dpr = window.devicePixelRatio || 1;
        const viewport = page.getViewport({ scale: scale });
        
        // Set canvas backing store size (scaled by DPR for crisp high-density display)
        canvas.width = viewport.width * dpr;
        canvas.height = viewport.height * dpr;
        
        // Force the visual size of the canvas element to change dynamically according to zoom scale
        canvas.style.width = `${viewport.width}px`;
        canvas.style.height = `${viewport.height}px`;
        
        // Scale the canvas drawing context to match the device pixel ratio
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        
        const renderContext = {
            canvasContext: ctx,
            viewport: viewport
        };
        
        const renderTask = page.render(renderContext);
        renderTask.promise.then(() => {
            pageRendering = false;
            if (pageNumPending !== null) {
                renderPage(pageNumPending);
                pageNumPending = null;
            }
        });
    });
    
    document.getElementById('viewer-page-info').textContent = `${num} / ${pdfDoc.numPages}`;
    document.getElementById('viewer-zoom-level').textContent = `${Math.round(scale * 100)}%`;
}

function queueRenderPage(num) {
    if (pageRendering) {
        pageNumPending = num;
    } else {
        renderPage(num);
    }
}

export function onPrevPage() {
    if (!pdfDoc || pageNum <= 1) return;
    pageNum--;
    queueRenderPage(pageNum);
}

export function onNextPage() {
    if (!pdfDoc || pageNum >= pdfDoc.numPages) return;
    pageNum++;
    queueRenderPage(pageNum);
}

export function closeViewer() {
    document.getElementById('viewer-overlay').hidden = true;
    document.body.style.overflow = '';
    pdfDoc = null;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    const menu = document.getElementById('viewer-open-menu');
    const menuBtn = document.getElementById('viewer-open-menu-btn');
    if (menu) menu.hidden = true;
    if (menuBtn) menuBtn.setAttribute('aria-expanded', 'false');
}

export function isViewerOpen() {
    return !document.getElementById('viewer-overlay').hidden;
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

function updateOpenMenu() {
    const container = document.getElementById('viewer-open-container');
    const menuBtn = document.getElementById('viewer-open-menu-btn');
    const menu = document.getElementById('viewer-open-menu');
    if (!container || !menuBtn || !menu) return;

    menu.innerHTML = '';
    const items = [];

    // 1. Current file option
    if (currentFilePath) {
        items.push(`
            <button class="viewer-open-menu-item action-open-current" data-path="${escapeHtml(currentFilePath)}">
                <span class="viewer-menu-icon">📄</span>
                <span class="truncate">Open Current File (${escapeHtml(currentFileName || 'Score')})</span>
            </button>
        `);
    }

    // 2. Companion / other score files
    const otherFiles = (allScoreFiles || []).filter(f => f.path !== currentFilePath && !isAudioFile(f.ext || f.name));
    if (otherFiles.length > 0) {
        items.push(`<div class="viewer-open-menu-divider"></div>`);
        items.push(`<div class="viewer-open-menu-section">Other Score Files</div>`);
        otherFiles.forEach(f => {
            const rawExt = (f.ext || '').replace('.', '');
            const ext = rawExt.toUpperCase() || 'FILE';
            const label = f.label || f.name;
            items.push(`
                <button class="viewer-open-menu-item" data-path="${escapeHtml(f.path)}">
                    <span class="badge badge-${escapeHtml(rawExt)}">${escapeHtml(ext)}</span>
                    <span class="truncate" title="${escapeHtml(f.name)}">${escapeHtml(label)}</span>
                </button>
            `);
        });
    }

    // 3. Score folder
    const folderPath = currentFilePath && currentFilePath.includes('/') 
        ? currentFilePath.substring(0, currentFilePath.lastIndexOf('/')) 
        : '';
    if (folderPath) {
        items.push(`<div class="viewer-open-menu-divider"></div>`);
        items.push(`
            <button class="viewer-open-menu-item action-open-folder" data-path="${escapeHtml(folderPath)}">
                <span class="viewer-menu-icon">📁</span>
                <span>Open Score Folder</span>
            </button>
        `);
    }

    // 4. Share PDF option
    if (currentFilePath && currentFilePath.toLowerCase().endsWith('.pdf')) {
        items.push(`<div class="viewer-open-menu-divider"></div>`);
        items.push(`
            <button class="viewer-open-menu-item action-share-pdf" data-path="${escapeHtml(currentFilePath)}">
                <span class="viewer-menu-icon">✉️</span>
                <span>Share PDF by Email...</span>
            </button>
        `);
    }

    menu.innerHTML = items.join('');

    menu.querySelectorAll('.viewer-open-menu-item').forEach(btn => {
        btn.addEventListener('click', async (e) => {
            e.stopPropagation();
            menu.hidden = true;
            menuBtn.setAttribute('aria-expanded', 'false');

            if (btn.classList.contains('action-share-pdf')) {
                openShareModal({
                    score: currentScore,
                    filePath: currentFilePath,
                    filename: currentFileName,
                    scoreFiles: allScoreFiles
                });
                return;
            }

            const targetPath = btn.dataset.path;
            if (targetPath) {
                const openBtn = document.getElementById('viewer-open-native');
                if (openBtn) openBtn.disabled = true;
                try {
                    await openInNativeApp(targetPath);
                } finally {
                    if (openBtn) openBtn.disabled = false;
                }
            }
        });
    });

    const hasOptions = items.length > 1;
    menuBtn.hidden = !hasOptions;
    if (hasOptions) {
        container.classList.add('has-dropdown');
    } else {
        container.classList.remove('has-dropdown');
    }
}
