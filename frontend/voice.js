(function () {
  "use strict";

  window.initNMVoice = function initNMVoice(deps) {
    const toast = (deps && deps.toast) || function () {};
    const esc = (window.NMUtils && window.NMUtils.esc) || function (s) { return String(s === null || s === undefined ? "" : s); };

    const SR = window.SpeechRecognition || window.webkitSpeechRecognition || null;
    const hasMediaRecorder = Boolean(
      navigator.mediaDevices &&
      typeof navigator.mediaDevices.getUserMedia === "function" &&
      typeof window.MediaRecorder === "function"
    );
    const isLocalHost = location.hostname === "localhost" || location.hostname === "127.0.0.1" || location.hostname === "[::1]";
    const isSecure = Boolean(window.isSecureContext || isLocalHost);
    const isSupported = Boolean(SR || hasMediaRecorder);

    const MODE_STORAGE_KEY = "nm_voice_mode";
    const MAX_REC_SEC = 60;
    const SILENCE_STOP_MS = 1200;
    const SPEECH_RMS_THRESHOLD = 0.015;

    let activeSession = null;
    let serverAvailable = null; // null = unknown, true = ready, false = unavailable
    let statusProbePromise = null;

    function probeServerStatus() {
      if (serverAvailable !== null) return Promise.resolve(serverAvailable);
      if (statusProbePromise) return statusProbePromise;
      statusProbePromise = fetch("/api/voice/status", { credentials: "same-origin" })
        .then(function (resp) { return resp.ok ? resp.json() : null; })
        .then(function (data) {
          if (data && typeof data.available === "boolean") {
            serverAvailable = data.available;
          }
          return serverAvailable;
        })
        .catch(function () { return serverAvailable; })
        .finally(function () { statusProbePromise = null; });
      return statusProbePromise;
    }

    function getMode() {
      try {
        const v = localStorage.getItem(MODE_STORAGE_KEY);
        if (v === "server" || v === "native" || v === "auto") return v;
      } catch (_err) { /* benign UI/storage fallback */ }
      return "auto";
    }

    function setMode(mode) {
      if (mode !== "auto" && mode !== "server" && mode !== "native") return;
      try {
        localStorage.setItem(MODE_STORAGE_KEY, mode);
      } catch (_err) { /* benign UI/storage fallback */ }
    }

    function isRealChromeOrEdge() {
      if (!SR) return false;
      const ua = navigator.userAgent || "";
      if (/YaBrowser|OPR\/|Firefox\/|SamsungBrowser\//i.test(ua)) return false;
      return /(Chrome|Edg)\//i.test(ua);
    }

    function shouldUseServer() {
      const mode = getMode();
      if (mode === "server") return hasMediaRecorder && serverAvailable !== false;
      if (mode === "native") return !SR && hasMediaRecorder && serverAvailable !== false;
      if (isRealChromeOrEdge()) return false;
      if (serverAvailable === false && SR) return false;
      return hasMediaRecorder && serverAvailable !== false;
    }

    function pickMimeType() {
      if (typeof window.MediaRecorder !== "function" || typeof window.MediaRecorder.isTypeSupported !== "function") {
        return "";
      }
      const candidates = [
        "audio/webm;codecs=opus",
        "audio/webm",
        "audio/ogg;codecs=opus",
        "audio/ogg",
        "audio/mp4",
      ];
      for (let i = 0; i < candidates.length; i++) {
        try {
          if (window.MediaRecorder.isTypeSupported(candidates[i])) return candidates[i];
        } catch (_err) { /* benign UI/storage fallback */ }
      }
      return "";
    }

    function formatTimer(sec) {
      const m = Math.floor(sec / 60);
      const s = sec % 60;
      return m + ":" + (s < 10 ? "0" + s : String(s));
    }

    function resetBtnVisual(btn) {
      if (!btn) return;
      btn.classList.remove("is-listening", "is-transcribing");
      btn.setAttribute("aria-pressed", "false");
      const lbl = btn.querySelector(".mic-status-lbl");
      if (lbl) lbl.textContent = "";
    }

    function flashBtnError(btn, msg) {
      if (btn) {
        btn.classList.add("is-error");
        setTimeout(function () { btn.classList.remove("is-error"); }, 2200);
      }
      if (msg) toast(msg, "error");
    }

    function stopActive() {
      if (!activeSession) return;
      const sess = activeSession;
      activeSession = null;
      try { sess.cancel(); } catch (_err) { /* benign UI/storage fallback */ }
      resetBtnVisual(sess.btn);
    }

    function micSvg() {
      return '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" y1="19" x2="12" y2="23"/><line x1="8" y1="23" x2="16" y2="23"/></svg>';
    }

    function renderButtonHtml(idOrAttr, titleText, extraClass) {
      const disabledAttr = !isSupported ? " disabled" : "";
      const tip = !isSupported
        ? "Голосовой ввод не поддерживается в этом браузере"
        : (!isSecure ? "Голосовой ввод работает только по HTTPS или на localhost" : (titleText || "Голосовой ввод"));
      const attrStr = idOrAttr.includes("=") ? idOrAttr : ('id="' + esc(idOrAttr) + '"');
      return (
        '<button type="button" class="mic-btn ' + (extraClass || "") + (!isSupported ? " is-unsupported" : "") + '" ' +
        attrStr + disabledAttr + ' aria-pressed="false" aria-label="' + esc(tip) + '" title="' + esc(tip) + '">' +
        '<span class="mic-dot"></span>' +
        micSvg() +
        '<span class="mic-status-lbl"></span>' +
        '</button>'
      );
    }

    function mapVoiceError(code) {
      if (code === "not-allowed" || code === "service-not-allowed") {
        return "Разрешите доступ к микрофону в браузере";
      }
      if (code === "no-speech") {
        return "Речь не распознана, попробуйте ещё раз";
      }
      if (code === "network") {
        return "Распознавание браузера недоступно";
      }
      if (code === "audio-capture") {
        return "Микрофон не найден";
      }
      if (code === "aborted") {
        return "";
      }
      return "Ошибка голосового ввода: " + (code || "неизвестная");
    }

    function mapMediaError(err) {
      const name = (err && err.name) || "";
      if (name === "NotAllowedError" || name === "PermissionDeniedError" || name === "SecurityError") {
        return "Разрешите доступ к микрофону в браузере";
      }
      if (name === "NotFoundError" || name === "DevicesNotFoundError") {
        return "Микрофон не найден";
      }
      if (name === "NotReadableError" || name === "TrackStartError") {
        return "Микрофон занят другим приложением";
      }
      return "Не удалось включить микрофон" + (err && err.message ? ": " + err.message : "");
    }

    function applyRecognizedText(inputEl, baseVal, recognized, onTextChange) {
      const combined = [baseVal, (recognized || "").trim()].filter(Boolean).join(" ");
      inputEl.value = combined;
      if (typeof onTextChange === "function") onTextChange(combined);
      try {
        inputEl.focus();
        inputEl.setSelectionRange(combined.length, combined.length);
      } catch (_err) { /* benign UI/storage fallback */ }
    }

    async function sendAudioToServer(blob, mimeType, signal, isInterim) {
      const url = isInterim ? "/api/voice/transcribe?lang=ru&interim=1" : "/api/voice/transcribe?lang=ru";
      const resp = await fetch(url, {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": mimeType || blob.type || "audio/webm" },
        body: blob,
        signal: signal,
      });
      let data = {};
      try { data = await resp.json(); } catch (_err) { /* benign UI/storage fallback */ }
      if (!resp.ok) {
        if (resp.status === 401) throw new Error("Требуется вход в аккаунт");
        if (resp.status === 413) throw new Error(data.error || "Запись слишком большая (максимум 10 МБ)");
        if (resp.status === 503) {
          serverAvailable = false;
          const err = new Error("Серверное распознавание речи не подключено");
          err.status = 503;
          throw err;
        }
        throw new Error(data.error || ("Ошибка распознавания (" + resp.status + ")"));
      }
      return data;
    }

    function startServerRecording(btn, inputEl, onTextChange) {
      if (!hasMediaRecorder) {
        toast("Запись с микрофона не поддерживается в этом браузере", "error");
        return;
      }

      const baseVal = (inputEl.value || "").trim();
      const lbl = btn.querySelector(".mic-status-lbl");
      let cancelled = false;
      let finishing = false;
      let stream = null;
      let recorder = null;
      let chunks = [];
      let timerId = null;
      let vadTimerId = null;
      let audioCtx = null;
      let finalController = null;
      let heardSpeech = false;
      let lastSpeechAt = 0;
      let startedAt = Date.now();
      let chosenMime = pickMimeType();

      function cleanupMedia() {
        if (timerId) { clearInterval(timerId); timerId = null; }
        if (vadTimerId) { clearInterval(vadTimerId); vadTimerId = null; }
        if (audioCtx) { try { audioCtx.close(); } catch (_err) { /* benign UI/storage fallback */ } audioCtx = null; }
        if (stream) {
          try { stream.getTracks().forEach(function (t) { t.stop(); }); } catch (_err) { /* benign UI/storage fallback */ }
          stream = null;
        }
      }

      function finishRecording() {
        if (cancelled || finishing) return;
        finishing = true;
        cleanupMedia();
        if (recorder && recorder.state !== "inactive") {
          try { recorder.stop(); } catch (_err) { /* benign UI/storage fallback */ }
        } else {
          if (activeSession === sess) activeSession = null;
          resetBtnVisual(btn);
        }
      }

      const sess = {
        btn: btn,
        kind: "server",
        finish: finishRecording,
        cancel: function () {
          cancelled = true;
          cleanupMedia();
          if (finalController) { try { finalController.abort(); } catch (_err) { /* benign UI/storage fallback */ } finalController = null; }
          if (recorder && recorder.state !== "inactive") {
            try { recorder.stop(); } catch (_err) { /* benign UI/storage fallback */ }
          }
        },
      };

      activeSession = sess;
      btn.classList.remove("is-error", "is-transcribing");
      btn.classList.add("is-listening");
      btn.setAttribute("aria-pressed", "true");
      if (lbl) lbl.textContent = "0:00";

      navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      }).then(function (mediaStream) {
        if (cancelled || activeSession !== sess) {
          try { mediaStream.getTracks().forEach(function (t) { t.stop(); }); } catch (_err) { /* benign UI/storage fallback */ }
          return;
        }
        stream = mediaStream;
        startedAt = Date.now();

        try {
          const opts = chosenMime ? { mimeType: chosenMime } : undefined;
          recorder = opts ? new window.MediaRecorder(stream, opts) : new window.MediaRecorder(stream);
          if (recorder.mimeType) chosenMime = recorder.mimeType;
        } catch (err) {
          cleanupMedia();
          if (activeSession === sess) activeSession = null;
          resetBtnVisual(btn);
          flashBtnError(btn, "Не удалось запустить запись: " + (err && err.message ? err.message : "ошибка"));
          return;
        }

        recorder.ondataavailable = function (ev) {
          if (ev && ev.data && ev.data.size > 0) {
            chunks.push(ev.data);
          }
        };

        recorder.onstop = function () {
          cleanupMedia();
          if (cancelled) {
            if (activeSession === sess) activeSession = null;
            resetBtnVisual(btn);
            return;
          }
          const blob = new Blob(chunks, { type: chosenMime || "audio/webm" });
          if (!blob.size) {
            if (activeSession === sess) activeSession = null;
            resetBtnVisual(btn);
            flashBtnError(btn, "Запись пустая, попробуйте ещё раз");
            return;
          }

          btn.classList.remove("is-listening");
          btn.classList.add("is-transcribing");
          if (lbl) lbl.textContent = "Распознаю…";

          finalController = new AbortController();
          sendAudioToServer(blob, chosenMime, finalController.signal, false)
            .then(function (data) {
              if (cancelled) return;
              const txt = (data && data.text ? String(data.text) : "").trim();
              if (txt) {
                applyRecognizedText(inputEl, baseVal, txt, onTextChange);
              } else {
                toast("Речь не распознана, попробуйте ещё раз", "info");
              }
            })
            .catch(function (err) {
              if (cancelled || (err && err.name === "AbortError")) return;
              if (err && err.status === 503 && SR) {
                if (activeSession === sess) activeSession = null;
                resetBtnVisual(btn);
                toast("Переключаю на встроенное распознавание браузера", "info");
                startNativeRecognition(btn, inputEl, onTextChange);
                return;
              }
              flashBtnError(btn, err && err.message ? err.message : "Не удалось распознать речь");
            })
            .finally(function () {
              if (activeSession === sess) {
                activeSession = null;
                resetBtnVisual(btn);
              }
            });
        };

        recorder.start(500);

        // Таймер и авто-стоп по лимиту 60 сек
        timerId = setInterval(function () {
          if (cancelled || finishing) return;
          const elapsedSec = Math.floor((Date.now() - startedAt) / 1000);
          if (lbl) lbl.textContent = formatTimer(elapsedSec);
          if (elapsedSec >= MAX_REC_SEC) {
            finishRecording();
          }
        }, 250);

        // Авто-стоп по тишине (~1.2 сек после речи) через AudioContext/AnalyserNode
        const AudioCtx = window.AudioContext || window.webkitAudioContext || null;
        if (AudioCtx) {
          try {
            audioCtx = new AudioCtx();
            const source = audioCtx.createMediaStreamSource(stream);
            const analyser = audioCtx.createAnalyser();
            analyser.fftSize = 1024;
            source.connect(analyser);
            const buf = new Float32Array(analyser.fftSize);
            vadTimerId = setInterval(function () {
              if (cancelled || finishing) return;
              analyser.getFloatTimeDomainData(buf);
              let sum = 0;
              for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i];
              const rms = Math.sqrt(sum / buf.length);
              const now = Date.now();
              if (rms >= SPEECH_RMS_THRESHOLD) {
                heardSpeech = true;
                lastSpeechAt = now;
              } else if (heardSpeech && (now - lastSpeechAt) >= SILENCE_STOP_MS && (now - startedAt) >= 1500) {
                finishRecording();
              }
            }, 100);
          } catch (_err) { /* benign UI/storage fallback */ }
        }
      }).catch(function (err) {
        cleanupMedia();
        if (activeSession === sess) activeSession = null;
        resetBtnVisual(btn);
        flashBtnError(btn, mapMediaError(err));
      });
    }

    function startNativeRecognition(btn, inputEl, onTextChange) {
      let rec;
      try {
        rec = new SR();
      } catch (_err) {
        if (hasMediaRecorder) {
          startServerRecording(btn, inputEl, onTextChange);
          return;
        }
        toast("Не удалось запустить голосовой ввод", "error");
        return;
      }
      rec.lang = "ru-RU";
      rec.interimResults = true;
      rec.continuous = true;

      const baseVal = (inputEl.value || "").trim();
      let finalText = "";
      let switchedToServer = false;

      const sess = {
        btn: btn,
        kind: "native",
        finish: function () {
          try { rec.stop(); } catch (_err) { /* benign UI/storage fallback */ }
        },
        cancel: function () {
          try { rec.stop(); } catch (_err) { /* benign UI/storage fallback */ }
        },
      };

      activeSession = sess;
      btn.classList.remove("is-error", "is-transcribing");
      btn.classList.add("is-listening");
      btn.setAttribute("aria-pressed", "true");
      const lbl = btn.querySelector(".mic-status-lbl");
      if (lbl) lbl.textContent = "Слушаю…";

      rec.onresult = function (ev) {
        let interim = "";
        for (let i = ev.resultIndex; i < ev.results.length; i++) {
          const chunk = (ev.results[i][0] && ev.results[i][0].transcript) || "";
          if (ev.results[i].isFinal) {
            finalText += (finalText ? " " : "") + chunk.trim();
          } else {
            interim += chunk;
          }
        }
        const combined = [baseVal, finalText, interim.trim()].filter(Boolean).join(" ");
        inputEl.value = combined;
        if (typeof onTextChange === "function") onTextChange(combined);
        try {
          inputEl.focus();
          inputEl.setSelectionRange(combined.length, combined.length);
        } catch (_err) { /* benign UI/storage fallback */ }
      };

      rec.onerror = function (ev) {
        const code = ev && ev.error;
        if ((code === "network" || code === "service-not-allowed") && hasMediaRecorder && serverAvailable !== false && getMode() !== "native") {
          switchedToServer = true;
          setMode("server");
          if (activeSession === sess) {
            activeSession = null;
            resetBtnVisual(btn);
          }
          toast("Переключаю на серверное распознавание", "info");
          startServerRecording(btn, inputEl, onTextChange);
          return;
        }
        const msg = mapVoiceError(code);
        if (msg) flashBtnError(btn, msg);
        if (activeSession === sess) stopActive();
      };

      rec.onend = function () {
        if (!switchedToServer && activeSession === sess) {
          stopActive();
        }
      };

      try {
        rec.start();
      } catch (err) {
        stopActive();
        toast("Не удалось включить микрофон: " + (err && err.message ? err.message : "ошибка"), "error");
      }
    }

    function attach(btn, inputEl, onTextChange) {
      if (!btn || !inputEl) return;
      btn.onclick = function (e) {
        e.preventDefault();
        e.stopPropagation();
        if (!isSupported) {
          toast("Голосовой ввод не поддерживается в этом браузере", "info");
          return;
        }
        if (!isSecure) {
          toast("Голосовой ввод работает только по HTTPS или на localhost", "error");
          return;
        }
        if (activeSession && activeSession.btn === btn) {
          if (btn.classList.contains("is-transcribing")) {
            stopActive();
          } else {
            activeSession.finish();
          }
          return;
        }
        stopActive();

        if (SR && serverAvailable === null && !isRealChromeOrEdge()) {
          probeServerStatus().then(function () {
            if (shouldUseServer()) {
              startServerRecording(btn, inputEl, onTextChange);
            } else {
              startNativeRecognition(btn, inputEl, onTextChange);
            }
          });
          return;
        }
        if (shouldUseServer()) {
          startServerRecording(btn, inputEl, onTextChange);
        } else if (SR) {
          startNativeRecognition(btn, inputEl, onTextChange);
        } else {
          flashBtnError(btn, "Голосовой ввод недоступен: серверный модуль речи не подключён");
        }
      };
    }

    window.NMVoice = {
      renderButtonHtml,
      attach,
      stopActive,
      isSupported,
      isSecure,
      getMode,
      setMode,
      shouldUseServer,
    };
    };
})();
