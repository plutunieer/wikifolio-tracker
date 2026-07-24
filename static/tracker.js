// Kleine Helfer fuer die Knoepfe. Bewusst ohne Bibliotheken.

function el(id) { return document.getElementById(id); }

async function post(pfad) {
  const antwort = await fetch(pfad, { method: 'POST' });
  if (!antwort.ok) throw new Error('Server antwortete mit ' + antwort.status);
  return antwort.json();
}

// ---- Anmeldestatus oben im Kopf und auf der Einstellungsseite ----------------
let statusLaeuft = false;

async function anmeldestatusPruefen() {
  if (statusLaeuft) return;
  statusLaeuft = true;
  try {
    const d = await post('/aktion/anmeldestatus');
    const lampe = el('anmelde-lampe');
    const text = el('anmelde-text');
    const warnung = el('anmelde-warnung');
    const text2 = el('anmelde-text-2');

    if (lampe) lampe.className = 'punkt ' + (d.angemeldet ? '' : (d.laeuft ? 'grau' : 'rot'));
    if (text) text.textContent = d.angemeldet ? 'Angemeldet' : d.meldung;
    if (text2) text2.textContent = d.meldung;
    if (warnung) warnung.classList.toggle('versteckt', d.angemeldet || d.laeuft);

    // Solange das Anmeldefenster offen ist: haeufiger nachsehen.
    if (d.laeuft) setTimeout(anmeldestatusPruefen, 3000);
  } catch (f) {
    const text = el('anmelde-text');
    if (text) text.textContent = 'Status unbekannt';
  } finally {
    statusLaeuft = false;
  }
}

// ---- Anmelden ---------------------------------------------------------------
async function anmelden(knopf) {
  const alt = knopf.textContent;
  knopf.disabled = true;
  knopf.textContent = 'Fenster wird geöffnet…';
  try {
    const d = await post('/aktion/anmelden');
    alert(d.meldung + '\n\nMelde dich im Fenster an. Sobald das erledigt ist, ' +
          'schliesst es sich von selbst und die Trades werden geholt.');
    setTimeout(anmeldestatusPruefen, 2000);
  } catch (f) {
    alert('Das Anmeldefenster liess sich nicht öffnen: ' + f.message);
  } finally {
    knopf.disabled = false;
    knopf.textContent = alt;
  }
}

['btn-anmelden', 'btn-anmelden-2'].forEach(function (id) {
  const knopf = el(id);
  if (knopf) knopf.addEventListener('click', function () { anmelden(knopf); });
});

// ---- Jetzt pruefen ----------------------------------------------------------
const btnPruefen = el('btn-pruefen');
if (btnPruefen) {
  btnPruefen.addEventListener('click', async function () {
    btnPruefen.disabled = true;
    const alt = btnPruefen.textContent;
    btnPruefen.textContent = 'Wird geprüft…';
    try {
      const d = await post('/aktion/pruefen');
      btnPruefen.textContent = alt;
      if (d.ok) {
        location.reload();
      } else {
        alert(d.meldung);
        anmeldestatusPruefen();
      }
    } catch (f) {
      alert('Der Abruf hat nicht geklappt: ' + f.message);
      btnPruefen.textContent = alt;
    } finally {
      btnPruefen.disabled = false;
    }
  });
}

// ---- Neu-Markierungen loeschen ---------------------------------------------
const btnGesehen = el('btn-gesehen');
if (btnGesehen) {
  btnGesehen.addEventListener('click', async function () {
    btnGesehen.disabled = true;
    try {
      await post('/aktion/gesehen');
      location.reload();
    } catch (f) {
      alert('Hat nicht geklappt: ' + f.message);
      btnGesehen.disabled = false;
    }
  });
}

// ---- Entfernen bestaetigen --------------------------------------------------
// Bewusst hier statt als inline-onsubmit: ein wikifolio-Name kommt von einer
// fremden Webseite und darf nie als Code im HTML landen.
document.querySelectorAll('.entfernen-form').forEach(function (form) {
  form.addEventListener('submit', function (e) {
    const name = form.dataset.name || 'dieses wikifolio';
    if (!confirm('„' + name + '“ entfernen?\n\nDie dazu gespeicherten Trades werden gelöscht.')) {
      e.preventDefault();
    }
  });
});

anmeldestatusPruefen();
