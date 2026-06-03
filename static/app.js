const state = {
  documents: [],
  errors: [],
  filtered: [],
};

const els = {
  uploadForm: document.querySelector("#uploadForm"),
  fileInput: document.querySelector("#fileInput"),
  statusBox: document.querySelector("#statusBox"),
  documentsTable: document.querySelector("#documentsTable"),
  countBadge: document.querySelector("#countBadge"),
  errorsSection: document.querySelector("#errorsSection"),
  errorsList: document.querySelector("#errorsList"),
  errorCountBadge: document.querySelector("#errorCountBadge"),
  searchInput: document.querySelector("#searchInput"),
  issuerFilter: document.querySelector("#issuerFilter"),
  receiverFilter: document.querySelector("#receiverFilter"),
  dateFilter: document.querySelector("#dateFilter"),
  detailDialog: document.querySelector("#detailDialog"),
  detailTitle: document.querySelector("#detailTitle"),
  detailSubtitle: document.querySelector("#detailSubtitle"),
  detailContent: document.querySelector("#detailContent"),
  closeDialogBtn: document.querySelector("#closeDialogBtn"),
  printBtn: document.querySelector("#printBtn"),
  pdfBtn: document.querySelector("#pdfBtn"),
  clearBtn: document.querySelector("#clearBtn"),
};

els.uploadForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!els.fileInput.files.length) {
    setStatus("Seleccione al menos un archivo XML o ZIP.", "error");
    return;
  }

  const formData = new FormData();
  for (const file of els.fileInput.files) {
    formData.append("files", file);
  }

  setStatus("Procesando archivos...", "info");
  const response = await fetch("/api/upload", { method: "POST", body: formData });
  const result = await response.json();
  if (!response.ok) {
    setStatus(result.detail || "No se pudieron procesar los archivos.", "error");
    return;
  }

  setStatus(`Importados: ${result.imported}. Con error: ${result.failed}.`, result.failed ? "warn" : "ok");
  els.fileInput.value = "";
  await loadDocuments();
});

els.searchInput.addEventListener("input", applyFilters);
els.issuerFilter.addEventListener("change", applyFilters);
els.receiverFilter.addEventListener("change", applyFilters);
els.dateFilter.addEventListener("change", applyFilters);
els.closeDialogBtn.addEventListener("click", () => els.detailDialog.close());
els.printBtn.addEventListener("click", () => window.print());
els.clearBtn.addEventListener("click", async () => {
  await fetch("/api/documents", { method: "DELETE" });
  setStatus("Datos temporales limpiados.", "ok");
  await loadDocuments();
});

async function loadDocuments() {
  const response = await fetch("/api/documents");
  const result = await response.json();
  state.documents = result.documents || [];
  state.errors = result.errors || [];
  populateFilters();
  applyFilters();
  renderErrors();
}

function populateFilters() {
  fillSelect(els.issuerFilter, uniqueValues(state.documents.map((doc) => doc.emisor_nombre)));
  fillSelect(els.receiverFilter, uniqueValues(state.documents.map((doc) => doc.receptor_nombre)));
}

function fillSelect(select, values) {
  const current = select.value;
  select.innerHTML = '<option value="">Todos</option>';
  values.forEach((value) => {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = value;
    select.appendChild(option);
  });
  select.value = values.includes(current) ? current : "";
}

function uniqueValues(values) {
  return Array.from(new Set(values.filter(Boolean))).sort((a, b) => a.localeCompare(b));
}

function applyFilters() {
  const term = normalize(els.searchInput.value);
  const issuer = els.issuerFilter.value;
  const receiver = els.receiverFilter.value;
  const date = els.dateFilter.value;

  state.filtered = state.documents.filter((doc) => {
    const dateOnly = (doc.fecha || "").slice(0, 10);
    const haystack = normalize([
      doc.fecha,
      doc.emisor_nombre,
      doc.emisor_rfc,
      doc.receptor_nombre,
      doc.receptor_rfc,
      doc.folio,
      doc.uuid,
      doc.total,
      doc.moneda,
      doc.pasajero,
      doc.pnr,
    ].join(" "));

    return (!term || haystack.includes(term))
      && (!issuer || doc.emisor_nombre === issuer)
      && (!receiver || doc.receptor_nombre === receiver)
      && (!date || dateOnly === date);
  });

  renderTable();
}

function renderTable() {
  els.documentsTable.innerHTML = "";
  els.countBadge.textContent = `${state.filtered.length} registro${state.filtered.length === 1 ? "" : "s"}`;

  if (!state.filtered.length) {
    const row = document.createElement("tr");
    row.innerHTML = '<td class="empty-row" colspan="11">No hay CFDI para mostrar.</td>';
    els.documentsTable.appendChild(row);
    return;
  }

  state.filtered.forEach((doc) => {
    const row = document.createElement("tr");
    row.innerHTML = `
      <td>${escapeHtml(formatDate(doc.fecha))}</td>
      <td>${escapeHtml(doc.emisor_nombre)}</td>
      <td>${escapeHtml(doc.emisor_rfc)}</td>
      <td>${escapeHtml(doc.receptor_nombre)}</td>
      <td>${escapeHtml(doc.folio_completo || doc.folio)}</td>
      <td>${escapeHtml(doc.uuid)}</td>
      <td class="numeric">${escapeHtml(formatMoney(doc.total))}</td>
      <td>${escapeHtml(doc.moneda)}</td>
      <td>${escapeHtml(doc.pasajero)}</td>
      <td>${escapeHtml(doc.pnr)}</td>
      <td><button class="button secondary" type="button" data-id="${doc.id}">Ver detalle</button></td>
    `;
    row.querySelector("button").addEventListener("click", () => showDetail(doc.id));
    els.documentsTable.appendChild(row);
  });
}

function renderErrors() {
  els.errorsSection.hidden = state.errors.length === 0;
  els.errorCountBadge.textContent = `${state.errors.length} error${state.errors.length === 1 ? "" : "es"}`;
  els.errorsList.innerHTML = "";
  state.errors.forEach((item) => {
    const li = document.createElement("li");
    li.textContent = `${item.file}: ${item.error}`;
    els.errorsList.appendChild(li);
  });
}

async function showDetail(id) {
  const response = await fetch(`/api/documents/${encodeURIComponent(id)}`);
  const doc = await response.json();

  els.detailTitle.textContent = doc.emisor_nombre || "Detalle CFDI";
  els.detailSubtitle.textContent = `${doc.receptor_nombre || ""} | ${doc.uuid || "Sin UUID"}`;
  els.pdfBtn.href = `/api/documents/${encodeURIComponent(id)}/pdf`;
  els.detailContent.innerHTML = renderDetail(doc);
  els.detailDialog.showModal();
}

function renderDetail(doc) {
  const airline = doc.aerolinea || {};
  const concepts = doc.conceptos || [];
  const airlineSection = Object.values(airline).some(Boolean)
    ? `
      <section>
        <h2>Datos de aerolinea</h2>
        <div class="detail-grid">
          ${detailItem("Pasajero", airline.pasajero)}
          ${detailItem("PNR", airline.pnr)}
          ${detailItem("Ruta", airline.ruta)}
          ${detailItem("Fecha de vuelo", airline.fecha_vuelo)}
          ${detailItem("TUA", formatMoney(airline.tua))}
          ${detailItem("Otros cargos", formatMoney(airline.otros_cargos))}
        </div>
      </section>`
    : "";

  return `
    <section class="detail-grid">
      ${detailItem("Proveedor", `${doc.emisor_nombre || ""} (${doc.emisor_rfc || ""})`)}
      ${detailItem("Cliente", `${doc.receptor_nombre || ""} (${doc.receptor_rfc || ""})`)}
      ${detailItem("Folio", doc.folio_completo || doc.folio)}
      ${detailItem("UUID", doc.uuid)}
      ${detailItem("Fecha", formatDate(doc.fecha))}
      ${detailItem("Forma de pago", doc.forma_pago)}
      ${detailItem("Metodo de pago", doc.metodo_pago)}
      ${detailItem("Total", `${formatMoney(doc.total)} ${doc.moneda || ""}`)}
    </section>

    <section>
      <h2>Conceptos</h2>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Descripcion</th>
              <th>Cantidad</th>
              <th>Valor unitario</th>
              <th>Importe</th>
              <th>Impuestos</th>
            </tr>
          </thead>
          <tbody>
            ${concepts.map(renderConceptRow).join("") || '<tr><td colspan="5">Sin conceptos.</td></tr>'}
          </tbody>
        </table>
      </div>
    </section>

    <section class="totals">
      <div><span>Subtotal</span><span>${escapeHtml(formatMoney(doc.subtotal))}</span></div>
      <div><span>IVA</span><span>${escapeHtml(formatMoney(doc.iva))}</span></div>
      <div><strong>Total</strong><strong>${escapeHtml(formatMoney(doc.total))}</strong></div>
    </section>
    ${airlineSection}
  `;
}

function renderConceptRow(concept) {
  const taxes = (concept.impuestos || [])
    .map((tax) => `${tax.tipo || ""} ${tax.tasa ? Number(tax.tasa) * 100 + "%" : ""}: ${formatMoney(tax.importe)}`)
    .join(", ");
  return `
    <tr>
      <td>${escapeHtml(concept.descripcion)}</td>
      <td class="numeric">${escapeHtml(concept.cantidad)}</td>
      <td class="numeric">${escapeHtml(formatMoney(concept.valor_unitario))}</td>
      <td class="numeric">${escapeHtml(formatMoney(concept.importe))}</td>
      <td>${escapeHtml(taxes)}</td>
    </tr>
  `;
}

function detailItem(label, value) {
  return `
    <div class="detail-item">
      <div class="detail-label">${escapeHtml(label)}</div>
      <div class="detail-value">${escapeHtml(value || "-")}</div>
    </div>
  `;
}

function setStatus(message, type) {
  els.statusBox.textContent = message;
  els.statusBox.dataset.type = type;
}

function formatDate(value) {
  if (!value) return "";
  return value.replace("T", " ");
}

function formatMoney(value) {
  if (value === undefined || value === null || value === "") return "";
  const number = Number(value);
  if (Number.isNaN(number)) return value;
  return number.toLocaleString("es-MX", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function normalize(value) {
  return String(value || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

loadDocuments();

