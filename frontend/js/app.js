/*
    Основной скрипт клиентской части приложения.

    Отвечает за всё взаимодействие пользователя с интерфейсом:
    - переключение разделов в боковом меню
    - сбор данных из форм и отправка запросов на сервер
    - отображение результатов генерации
    - загрузка файлов в базу знаний (через кнопку и перетаскивание)
    - управление списком документов базы знаний
    - всплывающие уведомления об успехе или ошибке

    Все запросы к серверу отправляются через fetch API.
    Адрес сервера берётся автоматически из текущего адреса страницы.
*/


// Базовый адрес сервера. Берём из адресной строки браузера,
// чтобы не прописывать адрес вручную.
var API_URL = window.location.origin;
var DEFAULT_REQUEST_TIMEOUT_MS = 240000;
var GENERATION_REQUEST_TIMEOUT_MS = 600000;


function sleep(ms) {
    return new Promise(function(resolve) {
        setTimeout(resolve, ms);
    });
}


function isTransientNetworkError(error) {
    var message = String(error && error.message || '').toLowerCase();
    return (
        message.indexOf('failed to fetch') !== -1 ||
        message.indexOf('network') !== -1 ||
        message.indexOf('err_network') !== -1 ||
        message.indexOf('load failed') !== -1
    );
}


async function fetchWithRetry(url, options, retryOptions) {
    retryOptions = retryOptions || {};
    var attempts = typeof retryOptions.attempts === 'number' ? retryOptions.attempts : 2;
    var timeoutMs = typeof retryOptions.timeoutMs === 'number' ? retryOptions.timeoutMs : DEFAULT_REQUEST_TIMEOUT_MS;
    var onRetry = retryOptions.onRetry;
    var lastError = null;

    for (var attempt = 0; attempt <= attempts; attempt++) {
        var controller = new AbortController();
        var timeoutId = setTimeout(function() {
            controller.abort();
        }, timeoutMs);
        try {
            var requestOptions = Object.assign({}, options, { signal: controller.signal });
            return await fetch(url, requestOptions);
        } catch (error) {
            lastError = error;
            if (error && error.name === 'AbortError') {
                throw new Error('Генерация заняла больше ' + Math.round(timeoutMs / 1000) + ' секунд. Для локального Qwen это обычно значит, что CPU слишком медленно считает ответ; можно повторить запрос, уменьшить QWEN_MAX_NEW_TOKENS или переключиться на Yandex.');
            }
            if (!isTransientNetworkError(error) || attempt === attempts) {
                throw error;
            }
            if (onRetry) onRetry(attempt + 1);
            await sleep(1200 * (attempt + 1));
        } finally {
            clearTimeout(timeoutId);
        }
    }

    throw lastError || new Error('Не удалось выполнить запрос');
}


// Конфигурация заголовков и описаний для каждого раздела.
// При переключении раздела эти тексты подставляются в шапку страницы.
var PAGE_CONFIG = {
    description: {
        title: 'Генерация описания товара',
        description: 'Создайте продающее описание на основе характеристик товара и базы знаний бренда',
    },
    review: {
        title: 'Ответ на отзыв покупателя',
        description: 'Сгенерируйте профессиональный ответ на отзыв с учетом тона общения бренда',
    },
    question: {
        title: 'Ответ на вопрос покупателя',
        description: 'Подготовьте точный и полезный ответ на вопрос о товаре или услуге',
    },
    complaint: {
        title: 'Ответ на жалобу покупателя',
        description: 'Создайте конструктивный ответ на жалобу с предложением решения',
    },
    bulk: {
        title: 'Массовая обработка (Excel)',
        description: 'Загрузите Excel-файл с товарами и получите файл с готовыми описаниями',
    },
    knowledge: {
        title: 'База знаний',
        description: 'Управляйте документами: описания брендов, шаблоны, тон общения и примеры текстов',
    },
};


// Текущий активный раздел. По умолчанию открывается "Описание товара".
var currentTask = 'description';


/* ========================================
   Навигация: переключение между разделами
   ======================================== */


/**
 * Переключает активный раздел интерфейса.
 *
 * При вызове этой функции происходит:
 * 1. Подсвечивается нужная кнопка в боковом меню
 * 2. Показывается соответствующая панель с формой
 * 3. Обновляется заголовок и описание в шапке
 * 4. Если выбран раздел "База знаний" -- загружается список файлов
 * 5. На мобильных устройствах закрывается боковое меню
 *
 * Параметр task -- строка с идентификатором раздела
 * (description, review, question, complaint, knowledge)
 */
function switchTask(task) {
    currentTask = task;

    // Убираем подсветку со всех кнопок меню
    // и подсвечиваем только нужную
    document.querySelectorAll('.nav-item').forEach(function(item) {
        item.classList.toggle('active', item.dataset.task === task);
    });

    // Скрываем все панели и показываем нужную
    document.querySelectorAll('.task-panel').forEach(function(panel) {
        panel.classList.remove('active');
    });
    var panel = document.getElementById('panel-' + task);
    if (panel) panel.classList.add('active');

    // Обновляем заголовок и описание в шапке страницы
    var config = PAGE_CONFIG[task];
    if (config) {
        document.getElementById('pageTitle').textContent = config.title;
        document.getElementById('pageDescription').textContent = config.description;
    }

    // При переходе в раздел "База знаний" загружаем список файлов
    if (task === 'knowledge') {
        loadKnowledgeBase();
    }

    // Закрываем мобильное меню, если оно было открыто
    var sidebar = document.getElementById('sidebar');
    sidebar.classList.remove('open');
    var overlay = document.querySelector('.sidebar-overlay');
    if (overlay) overlay.classList.remove('active');
}


/**
 * Открывает или закрывает боковое меню на мобильных устройствах.
 *
 * При первом вызове создаёт затемняющий фон (overlay),
 * который закрывает меню при нажатии на него.
 */
function toggleSidebar() {
    var sidebar = document.getElementById('sidebar');
    sidebar.classList.toggle('open');

    // Создаём затемняющий фон, если его ещё нет
    var overlay = document.querySelector('.sidebar-overlay');
    if (!overlay) {
        overlay = document.createElement('div');
        overlay.className = 'sidebar-overlay';
        overlay.onclick = function() {
            sidebar.classList.remove('open');
            overlay.classList.remove('active');
        };
        document.body.appendChild(overlay);
    }
    overlay.classList.toggle('active');
}


/* ========================================
   Генерация текста: запрос к серверу
   ======================================== */


/**
 * Отправляет запрос на генерацию текста.
 *
 * Последовательность действий:
 * 1. Считывает данные из полей формы текущего раздела
 * 2. Проверяет, что основное поле заполнено
 * 3. Переводит кнопку в состояние загрузки
 * 4. Показывает анимацию мерцающих полосок в области результата
 * 5. Отправляет POST-запрос на сервер (адрес /api/generate)
 * 6. При успехе -- показывает результат
 * 7. При ошибке -- показывает сообщение об ошибке
 * 8. В любом случае возвращает кнопку в обычное состояние
 *
 * Параметр taskType -- тип задачи (description, review и т.д.)
 */
async function generate(taskType) {
    var btn = document.querySelector('#panel-' + taskType + ' .btn-generate');
    var resultSection = document.getElementById('result-' + taskType);

    // Считываем данные из полей формы в зависимости от типа задачи
    var inputText = '';
    var productName = '';
    var productCategory = '';
    var additionalContext = '';

    if (taskType === 'description') {
        productName = document.getElementById('desc-product-name').value.trim();
        productCategory = document.getElementById('desc-product-category').value.trim();
        inputText = document.getElementById('desc-input').value.trim();
        additionalContext = document.getElementById('desc-context').value.trim();
    } else if (taskType === 'review') {
        inputText = document.getElementById('review-input').value.trim();
        additionalContext = document.getElementById('review-context').value.trim();
    } else if (taskType === 'question') {
        inputText = document.getElementById('question-input').value.trim();
        var questionProduct = document.getElementById('question-product');
        productName = questionProduct ? questionProduct.value.trim() : '';
        additionalContext = document.getElementById('question-context').value.trim();
    } else if (taskType === 'complaint') {
        inputText = document.getElementById('complaint-input').value.trim();
        additionalContext = document.getElementById('complaint-context').value.trim();
    }

    // Проверяем, что основное поле не пустое
    if (!inputText) {
        showToast('Заполните основное текстовое поле', 'error');
        return;
    }

    // Переводим кнопку в состояние загрузки: блокируем и меняем текст
    btn.disabled = true;
    btn.classList.add('loading');
    var originalText = btn.innerHTML;
    btn.innerHTML = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 12a9 9 0 1 1-6.219-8.56"/></svg> Генерация...';

    // Показываем анимацию загрузки в области результата
    resultSection.innerHTML = '<div class="result-content"><div class="result-header"><h3>Генерация ответа...</h3></div><p class="generation-hint">Если выбран Qwen, первый запуск загружает модель. Не закрывайте окно start_server.bat.</p><div class="loading-lines"><div class="loading-line shimmer"></div><div class="loading-line shimmer"></div><div class="loading-line shimmer"></div><div class="loading-line shimmer"></div><div class="loading-line shimmer"></div><div class="loading-line shimmer"></div></div></div>';

    try {
        // Собираем тело запроса
        var body = {
            task_type: taskType,
            input_text: inputText,
        };
        if (productName) body.product_name = productName;
        if (productCategory) body.product_category = productCategory;
        if (additionalContext) body.additional_context = additionalContext;

        // Отправляем POST-запрос на сервер
        var response = await fetchWithRetry(
            API_URL + '/api/generate',
            {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(body),
            },
            {
                attempts: 2,
                timeoutMs: GENERATION_REQUEST_TIMEOUT_MS,
                onRetry: function() {
                    resultSection.innerHTML = '<div class="result-content"><div class="result-header"><h3>Сервер готовит модель...</h3></div><p class="generation-hint">Повторяю запрос после временного сетевого сбоя.</p><div class="loading-lines"><div class="loading-line shimmer"></div><div class="loading-line shimmer"></div><div class="loading-line shimmer"></div><div class="loading-line shimmer"></div></div></div>';
                },
            }
        );

        // Если сервер вернул ошибку -- выбрасываем исключение
        if (!response.ok) {
            var err = await response.json().catch(function() { return {}; });
            throw new Error(err.detail || 'Ошибка сервера: ' + response.status);
        }

        // Показываем результат генерации
        var data = await response.json();
        displayResult(resultSection, data);
        showToast('Текст успешно сгенерирован', 'success');

    } catch (error) {
        // При ошибке показываем сообщение с красной иконкой
        resultSection.innerHTML = '<div class="result-placeholder"><svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="var(--error)" stroke-width="1.5"><circle cx="12" cy="12" r="10"/><line x1="15" y1="9" x2="9" y2="15"/><line x1="9" y1="9" x2="15" y2="15"/></svg><p style="color: var(--error)">Ошибка генерации</p><span>' + error.message + '</span></div>';
        showToast('Ошибка: ' + error.message, 'error');

    } finally {
        // Возвращаем кнопку в обычное состояние
        btn.disabled = false;
        btn.classList.remove('loading');
        btn.innerHTML = originalText;
    }
}


/**
 * Отображает результат генерации в указанном контейнере.
 *
 * Показывает сгенерированный текст, кнопку копирования
 * и список файлов-источников из базы знаний (если они были использованы).
 *
 * Параметры:
 *   container -- DOM-элемент, в который вставляется результат
 *   data      -- объект с полями result (текст), sources (список источников)
 */
function displayResult(container, data) {
    // Формируем блок с источниками, если они есть
    var sourcesHtml = '';
    if (data.sources && data.sources.length > 0) {
        var tags = data.sources.map(function(s) {
            // Извлекаем только имя файла из полного пути
            var name = s.split(/[\\/]/).pop();
            return '<span class="source-tag">' + name + '</span>';
        }).join('');
        sourcesHtml = '<div class="result-sources"><h4>Источники из базы знаний</h4>' + tags + '</div>';
    }

    var validationHtml = '';
    if (typeof data.validation_score === 'number') {
        var scoreClass = data.validation_score >= 0.8 ? 'ok' : (data.validation_score >= 0.5 ? 'warn' : 'bad');
        var issues = data.validation_issues && data.validation_issues.length
            ? data.validation_issues.map(function(issue) {
                return '<li>' + escapeHtml(issue) + '</li>';
            }).join('')
            : '<li>OK</li>';
        validationHtml = '<div class="result-validation ' + scoreClass + '"><div class="validation-score">Score: ' + data.validation_score.toFixed(2) + '</div><ul>' + issues + '</ul></div>';
    }

    container.innerHTML = '<div class="result-content"><div class="result-header"><h3>Результат</h3><button type="button" class="btn-copy" onclick="copyResult(this)"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg> Копировать</button></div><div class="result-text">' + escapeHtml(data.result) + '</div>' + validationHtml + sourcesHtml + '</div>';
}


/**
 * Копирует сгенерированный текст в буфер обмена.
 *
 * После копирования на 2 секунды меняет текст кнопки на "Скопировано",
 * затем возвращает обратно.
 *
 * Параметр btn -- кнопка "Копировать", на которую нажали
 */
function copyResult(btn) {
    var text = btn.closest('.result-content').querySelector('.result-text').textContent;

    navigator.clipboard.writeText(text).then(function() {
        btn.classList.add('copied');
        btn.innerHTML = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="20,6 9,17 4,12"/></svg> Скопировано';

        // Через 2 секунды возвращаем обычный текст кнопки
        setTimeout(function() {
            btn.classList.remove('copied');
            btn.innerHTML = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg> Копировать';
        }, 2000);
    });
}


/**
 * Экранирует HTML-символы в тексте, чтобы предотвратить
 * выполнение вредоносного кода (XSS-атаки).
 *
 * Например, символ < будет заменён на безопасный код,
 * и браузер покажет его как текст, а не как тег.
 */
function escapeHtml(text) {
    var div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}


/* ========================================
   База знаний: загрузка списка файлов
   ======================================== */


/**
 * Загружает и отображает список файлов базы знаний.
 *
 * Отправляет GET-запрос на /api/knowledge,
 * получает список файлов с именами и размерами,
 * и формирует HTML-карточки для каждого файла.
 * У каждой карточки есть кнопка удаления.
 */
async function loadKnowledgeBase() {
    var filesList = document.getElementById('filesList');
    filesList.innerHTML = '<div class="files-loading">Загрузка...</div>';

    try {
        var response = await fetch(API_URL + '/api/knowledge');
        if (!response.ok) throw new Error('Ошибка загрузки');
        var data = await response.json();

        // Если файлов нет -- показываем сообщение
        if (data.files.length === 0) {
            filesList.innerHTML = '<div class="files-empty">Нет загруженных документов</div>';
            return;
        }

        // Формируем карточку для каждого файла
        filesList.innerHTML = data.files.map(function(file) {
            return '<div class="file-item"><div class="file-info"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14.5 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7.5L14.5 2z"/><polyline points="14,2 14,8 20,8"/></svg><div><div class="file-name">' + escapeHtml(file.filename) + '</div><div class="file-size">' + file.size_kb + ' КБ</div></div></div><button type="button" class="btn-delete" onclick="deleteFile(\'' + escapeHtml(file.filename) + '\')" title="Удалить"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3,6 5,6 21,6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/></svg></button></div>';
        }).join('');

    } catch (error) {
        filesList.innerHTML = '<div class="files-empty" style="color: var(--error)">Ошибка загрузки: ' + error.message + '</div>';
    }
}


/**
 * Удаляет файл из базы знаний.
 *
 * Перед удалением показывает диалог подтверждения.
 * После удаления обновляет список файлов.
 *
 * Параметр filename -- имя файла для удаления
 */
async function deleteFile(filename) {
    if (!confirm('Удалить файл "' + filename + '"?')) return;

    try {
        var response = await fetch(API_URL + '/api/knowledge/' + encodeURIComponent(filename), {
            method: 'DELETE',
        });
        if (!response.ok) throw new Error('Ошибка удаления');

        showToast('Файл "' + filename + '" удален', 'success');
        loadKnowledgeBase();

    } catch (error) {
        showToast('Ошибка: ' + error.message, 'error');
    }
}


/* ========================================
   Загрузка файлов в базу знаний
   ======================================== */


/**
 * Инициализирует область загрузки файлов.
 *
 * Настраивает обработчики событий:
 * - клик по области -- открывает диалог выбора файла
 * - перетаскивание файла -- подсвечивает область и загружает файл
 * - выбор файла через диалог -- запускает загрузку
 *
 * Вызывается один раз при загрузке страницы.
 */
function initUpload() {
    var uploadArea = document.getElementById('uploadArea');
    var fileInput = document.getElementById('fileInput');

    // Клик по области открывает стандартный диалог выбора файла
    uploadArea.addEventListener('click', function() {
        fileInput.click();
    });

    // При перетаскивании файла подсвечиваем область
    uploadArea.addEventListener('dragover', function(e) {
        e.preventDefault();
        uploadArea.classList.add('dragover');
    });

    // Убираем подсветку, когда файл уводят за пределы области
    uploadArea.addEventListener('dragleave', function() {
        uploadArea.classList.remove('dragover');
    });

    // Обработка сброса файла в область
    uploadArea.addEventListener('drop', function(e) {
        e.preventDefault();
        uploadArea.classList.remove('dragover');
        var files = e.dataTransfer.files;
        if (files.length > 0) uploadFile(files[0]);
    });

    // Обработка выбора файла через диалог
    fileInput.addEventListener('change', function() {
        if (fileInput.files.length > 0) {
            uploadFile(fileInput.files[0]);
            fileInput.value = '';
        }
    });
}


/**
 * Загружает выбранный файл на сервер.
 *
 * Проверяет формат (только .txt), показывает статус загрузки,
 * отправляет файл через POST-запрос на /api/upload
 * и обновляет список файлов после успешной загрузки.
 *
 * Параметр file -- объект File из диалога выбора или перетаскивания
 */
async function uploadFile(file) {
    var status = document.getElementById('uploadStatus');

    // Проверяем расширение файла
    if (!file.name.endsWith('.txt')) {
        status.textContent = 'Поддерживаются только .txt файлы';
        status.className = 'upload-status error';
        return;
    }

    status.textContent = 'Загрузка и индексация...';
    status.className = 'upload-status';

    try {
        // Формируем данные для отправки
        var formData = new FormData();
        formData.append('file', file);

        // Отправляем файл на сервер
        var response = await fetch(API_URL + '/api/upload', {
            method: 'POST',
            body: formData,
        });

        if (!response.ok) {
            var err = await response.json().catch(function() { return {}; });
            throw new Error(err.detail || 'Ошибка загрузки');
        }

        // Показываем результат загрузки
        var data = await response.json();
        status.textContent = data.filename + ' загружен (' + data.chunks_count + ' фрагментов)';
        status.className = 'upload-status success';
        showToast(data.message, 'success');

        // Обновляем список файлов
        loadKnowledgeBase();

    } catch (error) {
        status.textContent = error.message;
        status.className = 'upload-status error';
        showToast('Ошибка: ' + error.message, 'error');
    }
}


/* ========================================
   Всплывающие уведомления (тосты)
   ======================================== */


/**
 * Показывает всплывающее уведомление в правом нижнем углу экрана.
 *
 * Уведомление автоматически скрывается через 3.5 секунды.
 *
 * Параметры:
 *   message -- текст уведомления
 *   type    -- тип: 'success' (зелёный), 'error' (красный), 'info'
 */
function showToast(message, type) {
    type = type || 'info';
    var toast = document.getElementById('toast');
    toast.textContent = message;
    toast.className = 'toast show toast-' + type;

    setTimeout(function() {
        toast.classList.remove('show');
    }, 3500);
}


/* ========================================
   Массовая обработка через Excel
   ======================================== */


/**
 * Скачивает шаблон Excel-файла для массовой загрузки товаров.
 *
 * Отправляет GET-запрос на сервер, получает файл в ответ
 * и автоматически открывает диалог сохранения в браузере.
 */
function downloadTemplate() {
    window.location.href = API_URL + '/api/bulk/template';
    showToast('Шаблон Excel скачивается', 'success');
}


/**
 * Инициализирует область загрузки Excel-файлов для массовой обработки.
 *
 * Настраивает обработчики перетаскивания и выбора файлов
 * для области #bulkUploadArea.
 */
function initBulkUpload() {
    var uploadArea = document.getElementById('bulkUploadArea');
    var fileInput = document.getElementById('bulkFileInput');

    if (!uploadArea || !fileInput) return;

    uploadArea.addEventListener('click', function() {
        fileInput.click();
    });

    uploadArea.addEventListener('dragover', function(e) {
        e.preventDefault();
        uploadArea.classList.add('dragover');
    });

    uploadArea.addEventListener('dragleave', function() {
        uploadArea.classList.remove('dragover');
    });

    uploadArea.addEventListener('drop', function(e) {
        e.preventDefault();
        uploadArea.classList.remove('dragover');
        var files = e.dataTransfer.files;
        if (files.length > 0) processBulkFile(files[0]);
    });

    fileInput.addEventListener('change', function() {
        if (fileInput.files.length > 0) {
            processBulkFile(fileInput.files[0]);
            fileInput.value = '';
        }
    });
}


/**
 * Загружает заполненный Excel-файл на сервер для массовой обработки.
 *
 * После обработки сервер возвращает файл с заполненными описаниями,
 * который автоматически скачивается в браузере.
 *
 * Параметр file -- выбранный .xlsx файл
 */
async function processBulkFile(file) {
    var status = document.getElementById('bulkStatus');

    if (!file.name.endsWith('.xlsx')) {
        status.textContent = 'Поддерживаются только .xlsx файлы (формат Excel)';
        status.className = 'upload-status error';
        return;
    }

    // Получаем выбранный тип задачи из выпадающего списка
    var taskType = document.getElementById('bulk-task-type').value;

    status.textContent = 'Обработка файла... Это может занять несколько минут, не закрывайте страницу.';
    status.className = 'upload-status';

    try {
        var formData = new FormData();
        formData.append('file', file);

        // Отправляем файл с указанием типа задачи
        var response = await fetch(API_URL + '/api/bulk/process?task_type=' + taskType, {
            method: 'POST',
            body: formData,
        });

        if (!response.ok) {
            var err = await response.json().catch(function() { return {}; });
            throw new Error(err.detail || 'Ошибка обработки');
        }

        // Получаем файл-результат и скачиваем его
        var blob = await response.blob();
        var url = window.URL.createObjectURL(blob);
        var a = document.createElement('a');
        a.href = url;
        a.download = 'rezultat_obrabotki.xlsx';
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        window.URL.revokeObjectURL(url);

        status.textContent = 'Готово! Файл с результатами скачан.';
        status.className = 'upload-status success';
        showToast('Массовая обработка завершена, файл скачан', 'success');

    } catch (error) {
        status.textContent = error.message;
        status.className = 'upload-status error';
        showToast('Ошибка: ' + error.message, 'error');
    }
}


/* ========================================
   Запуск при загрузке страницы
   ======================================== */


// Когда страница полностью загрузилась, инициализируем
// обработчики событий для областей загрузки файлов.
document.addEventListener('DOMContentLoaded', function() {
    initUpload();
    initBulkUpload();
});
