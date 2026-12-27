/** ReceiptsScreen tests: list, scan (TVA + confidence), attach, drafts, tags, filters. */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, userEvent, waitFor } from "@testing-library/react-native";
import * as ImagePicker from "expo-image-picker";
import { ApiRequestError } from "../api/client";
import {
  addDocumentTag,
  fetchDocuments,
  removeDocumentTag,
  updateDocumentRetention,
  uploadDocument,
} from "../api/documents";
import {
  attachReceipt,
  confirmDraft,
  createDraft,
  discardDraft,
  scanReceipt,
} from "../api/receipts";
import type {
  DocumentItem,
  DocumentList,
  ReceiptDraft,
  ReceiptScan,
  Transaction,
} from "../api/types";
import { ReceiptsScreen } from "../screens/receipts/ReceiptsScreen";
import { ThemeProvider } from "../theme/ThemeProvider";

jest.mock("expo-image-picker", () => ({
  launchImageLibraryAsync: jest.fn(),
}));

jest.mock("../api/documents", () => ({
  fetchDocuments: jest.fn(),
  uploadDocument: jest.fn(),
  deleteDocument: jest.fn(),
  addDocumentTag: jest.fn(),
  removeDocumentTag: jest.fn(),
  updateDocumentRetention: jest.fn(),
}));

jest.mock("../api/receipts", () => ({
  scanReceipt: jest.fn(),
  fetchLastScan: jest.fn(),
  attachReceipt: jest.fn(),
  createDraft: jest.fn(),
  confirmDraft: jest.fn(),
  discardDraft: jest.fn(),
}));

const mockedPick = jest.mocked(ImagePicker.launchImageLibraryAsync);
const mockedFetch = jest.mocked(fetchDocuments);
const mockedUpload = jest.mocked(uploadDocument);
const mockedScan = jest.mocked(scanReceipt);
const mockedAttach = jest.mocked(attachReceipt);
const mockedCreateDraft = jest.mocked(createDraft);
const mockedConfirmDraft = jest.mocked(confirmDraft);
const mockedDiscardDraft = jest.mocked(discardDraft);
const mockedAddTag = jest.mocked(addDocumentTag);
const mockedRemoveTag = jest.mocked(removeDocumentTag);
const mockedUpdateRetention = jest.mocked(updateDocumentRetention);

function draft(overrides: Partial<ReceiptDraft> = {}): ReceiptDraft {
  return {
    status: "pending",
    amount: "45.500",
    date: "2026-12-05T00:00:00Z",
    note: "MONOPRIX",
    createdAt: "2026-12-05T10:05:00Z",
    transactionId: null,
    ...overrides,
  };
}

function document(overrides: Partial<DocumentItem> = {}): DocumentItem {
  return {
    id: "doc-1",
    filename: "recu-monoprix.png",
    contentType: "image/png",
    size: 2048,
    sha256: "a".repeat(64),
    transactionId: null,
    tags: [],
    retention: false,
    uploadedAt: "2026-12-03T10:00:00Z",
    draft: null,
    ...overrides,
  };
}

/** A one-page list payload (the fetchDocuments contract since Task 11). */
function page(items: DocumentItem[], overrides: Partial<DocumentList> = {}): DocumentList {
  return {
    items,
    page: 1,
    pageSize: 20,
    total: items.length,
    totalPages: items.length > 0 ? 1 : 0,
    ...overrides,
  };
}

function transaction(overrides: Partial<Transaction> = {}): Transaction {
  return {
    id: "tx-1",
    type: "expense",
    amount: "45.500",
    currency: "TND",
    category: {
      id: "cat-1",
      name: "Alimentation",
      kind: "expense",
      color: "#1E90FF",
      createdAt: "2026-12-01T00:00:00Z",
      version: 1,
    },
    account: null,
    note: null,
    date: "2026-12-05T00:00:00Z",
    createdAt: "2026-12-05T09:00:00Z",
    version: 1,
    scope: null,

    latitude: null,
    longitude: null,
    ...overrides,
  };
}

function scan(overrides: Partial<ReceiptScan> = {}): ReceiptScan {
  return {
    document: document(),
    status: "parsed",
    merchant: "MONOPRIX",
    date: "2026-12-05T00:00:00Z",
    amount: "45.500",
    vat: "7.269",
    vatRate: 19,
    confidence: 86,
    ocrConfidence: 85,
    text: "MONOPRIX\nTVA 19% 7.269\nTOTAL 45.500",
    scannedAt: "2026-12-05T10:00:00Z",
    matches: [transaction()],
    ...overrides,
  };
}

async function renderScreen() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <ThemeProvider>
        <ReceiptsScreen />
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

describe("ReceiptsScreen", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockedFetch.mockResolvedValue(page([]));
  });

  it("shows the empty state when no receipt exists", async () => {
    const { getByText } = await renderScreen();
    await waitFor(() => {
      expect(getByText("Aucun reçu")).toBeOnTheScreen();
    });
    expect(getByText("Ajoutez une photo de reçu pour lancer l'OCR.")).toBeOnTheScreen();
  });

  it("lists documents with a scan action for images", async () => {
    mockedFetch.mockResolvedValue(page([document()]));
    const { getByText, getByRole } = await renderScreen();

    await waitFor(() => {
      expect(getByText("recu-monoprix.png")).toBeOnTheScreen();
    });
    expect(getByRole("button", { name: "Scanner" })).toBeOnTheScreen();
  });

  it("marks linked receipts and hides the scan action for PDFs", async () => {
    mockedFetch.mockResolvedValue(
      page([
        document({ id: "doc-linked", transactionId: "tx-1" }),
        document({ id: "doc-pdf", filename: "facture.pdf", contentType: "application/pdf" }),
      ]),
    );
    const { getByText, queryByRole } = await renderScreen();

    await waitFor(() => {
      expect(getByText("Lié à une transaction")).toBeOnTheScreen();
    });
    expect(getByText("facture.pdf")).toBeOnTheScreen();
    expect(queryByRole("button", { name: "Scanner" })).toBeNull();
  });

  it("scans a receipt, shows parsed fields, TVA, confidence and links a match", async () => {
    mockedFetch.mockResolvedValue(page([document()]));
    mockedScan.mockResolvedValue(scan());
    mockedAttach.mockResolvedValue(document({ transactionId: "tx-1" }));
    const user = userEvent.setup();
    const { getByRole, getByText } = await renderScreen();

    await waitFor(() => {
      expect(getByRole("button", { name: "Scanner" })).toBeOnTheScreen();
    });
    await user.press(getByRole("button", { name: "Scanner" }));

    await waitFor(() => {
      expect(mockedScan).toHaveBeenCalledWith("doc-1");
    });
    await waitFor(() => {
      expect(getByText("Commerçant : MONOPRIX")).toBeOnTheScreen();
    });
    expect(getByText("Reçu lu")).toBeOnTheScreen();
    expect(getByText("45,500 TND · 5 déc. 2026")).toBeOnTheScreen();
    // Phase 3: TVA (with rate) and the confidence score.
    expect(getByText("TVA 19 % : 7,269 TND")).toBeOnTheScreen();
    expect(getByText("Confiance : 86 %")).toBeOnTheScreen();

    await user.press(getByRole("button", { name: "Lier · 45,500 TND" }));
    await waitFor(() => {
      expect(mockedAttach).toHaveBeenCalledWith("doc-1", "tx-1");
    });
    await waitFor(() => {
      expect(getByText("Reçu lié à la transaction.")).toBeOnTheScreen();
    });
  });

  it("shows the TVA line without a rate when the receipt printed none", async () => {
    mockedFetch.mockResolvedValue(page([document()]));
    mockedScan.mockResolvedValue(scan({ vat: "0.300", vatRate: null }));
    const user = userEvent.setup();
    const { getByRole, getByText } = await renderScreen();

    await waitFor(() => {
      expect(getByRole("button", { name: "Scanner" })).toBeOnTheScreen();
    });
    await user.press(getByRole("button", { name: "Scanner" }));

    await waitFor(() => {
      expect(getByText("TVA : 0,300 TND")).toBeOnTheScreen();
    });
  });

  it("shows the no-match hint when the scan finds nothing", async () => {
    mockedFetch.mockResolvedValue(page([document()]));
    mockedScan.mockResolvedValue(scan({ matches: [] }));
    const user = userEvent.setup();
    const { getByRole, getByText } = await renderScreen();

    await waitFor(() => {
      expect(getByRole("button", { name: "Scanner" })).toBeOnTheScreen();
    });
    await user.press(getByRole("button", { name: "Scanner" }));

    await waitFor(() => {
      expect(getByText("Aucune transaction correspondante.")).toBeOnTheScreen();
    });
  });

  it("uploads a picked photo and auto-scans it", async () => {
    mockedPick.mockResolvedValue({
      canceled: false,
      assets: [
        {
          assetId: "1",
          base64: "aGVsbG8=",
          fileName: "photo-recu.jpg",
          fileSize: 2048,
          height: 100,
          width: 100,
          mimeType: "image/jpeg",
          uri: "file:///tmp/photo-recu.jpg",
        } as never,
      ],
    } as never);
    const uploaded = document({
      id: "doc-new",
      filename: "photo-recu.jpg",
      contentType: "image/jpeg",
    });
    // The upload invalidates the documents query; the refetch returns the new row.
    mockedFetch.mockResolvedValue(page([uploaded]));
    mockedUpload.mockResolvedValue(uploaded);
    mockedScan.mockResolvedValue(scan({ document: uploaded }));
    const user = userEvent.setup();
    const { getByRole, getByText } = await renderScreen();

    await waitFor(() => {
      expect(getByRole("button", { name: "Ajouter un reçu" })).toBeOnTheScreen();
    });
    await user.press(getByRole("button", { name: "Ajouter un reçu" }));

    await waitFor(() => {
      expect(mockedUpload).toHaveBeenCalledWith("photo-recu.jpg", "aGVsbG8=", null);
    });
    await waitFor(() => {
      expect(mockedScan).toHaveBeenCalledWith("doc-new");
    });
    await waitFor(() => {
      expect(getByText("Commerçant : MONOPRIX")).toBeOnTheScreen();
    });
  });

  it("creates a pending draft from a scan", async () => {
    mockedFetch.mockResolvedValue(page([document()]));
    mockedScan.mockResolvedValue(scan({ matches: [] }));
    mockedCreateDraft.mockResolvedValue(document({ draft: draft() }));
    const user = userEvent.setup();
    const { getByRole } = await renderScreen();

    await waitFor(() => {
      expect(getByRole("button", { name: "Scanner" })).toBeOnTheScreen();
    });
    await user.press(getByRole("button", { name: "Scanner" }));
    await waitFor(() => {
      expect(getByRole("button", { name: "Créer un brouillon" })).toBeOnTheScreen();
    });
    await user.press(getByRole("button", { name: "Créer un brouillon" }));

    await waitFor(() => {
      expect(mockedCreateDraft).toHaveBeenCalledWith("doc-1");
    });
  });

  it("renders a pending draft from the document list and confirms it", async () => {
    mockedFetch.mockResolvedValue(page([document({ draft: draft() })]));
    mockedConfirmDraft.mockResolvedValue({
      transaction: transaction(),
      document: document({
        transactionId: "tx-1",
        draft: draft({ status: "confirmed", transactionId: "tx-1" }),
      }),
    });
    const user = userEvent.setup();
    const { getByRole, getByText } = await renderScreen();

    await waitFor(() => {
      expect(getByText("Brouillon en attente")).toBeOnTheScreen();
    });
    expect(getByText("45,500 TND · 5 déc. 2026")).toBeOnTheScreen();
    expect(getByText("MONOPRIX")).toBeOnTheScreen();

    await user.press(getByRole("button", { name: "Confirmer" }));
    await waitFor(() => {
      expect(mockedConfirmDraft).toHaveBeenCalledWith("doc-1", {});
    });
    await waitFor(() => {
      expect(getByText("Transaction créée et liée au reçu.")).toBeOnTheScreen();
    });
  });

  it("requires typing the date to confirm a draft whose scan had none", async () => {
    mockedFetch.mockResolvedValue(page([document({ draft: draft({ date: null }) })]));
    const user = userEvent.setup();
    const { getByRole, getByLabelText, getByText } = await renderScreen();

    await waitFor(() => {
      expect(getByLabelText("Date du reçu (AAAA-MM-JJ)")).toBeOnTheScreen();
    });

    // Confirming without a date shows a hint, nothing is sent.
    await user.press(getByRole("button", { name: "Confirmer" }));
    await waitFor(() => {
      expect(getByText("Saisissez la date du reçu (AAAA-MM-JJ).")).toBeOnTheScreen();
    });
    expect(mockedConfirmDraft).not.toHaveBeenCalled();

    // Typing the date sends it as the confirm override.
    await user.type(getByLabelText("Date du reçu (AAAA-MM-JJ)"), "2026-12-06");
    mockedConfirmDraft.mockResolvedValue({
      transaction: transaction(),
      document: document({ transactionId: "tx-1" }),
    });
    await user.press(getByRole("button", { name: "Confirmer" }));
    await waitFor(() => {
      expect(mockedConfirmDraft).toHaveBeenCalledWith("doc-1", { date: "2026-12-06" });
    });
  });

  it("discards a pending draft", async () => {
    mockedFetch.mockResolvedValue(page([document({ draft: draft() })]));
    mockedDiscardDraft.mockResolvedValue(document());
    const user = userEvent.setup();
    const { getByRole, getByText } = await renderScreen();

    await waitFor(() => {
      expect(getByText("Brouillon en attente")).toBeOnTheScreen();
    });
    await user.press(getByRole("button", { name: "Abandonner" }));

    await waitFor(() => {
      expect(mockedDiscardDraft).toHaveBeenCalledWith("doc-1");
    });
    await waitFor(() => {
      expect(getByText("Brouillon abandonné.")).toBeOnTheScreen();
    });
  });

  it("shows a French error when draft creation fails", async () => {
    mockedFetch.mockResolvedValue(page([document()]));
    mockedScan.mockResolvedValue(scan({ matches: [] }));
    mockedCreateDraft.mockRejectedValue(
      new ApiRequestError(409, "receipt_draft_exists", "A pending draft already exists."),
    );
    const user = userEvent.setup();
    const { getByRole, getByText } = await renderScreen();

    await waitFor(() => {
      expect(getByRole("button", { name: "Scanner" })).toBeOnTheScreen();
    });
    await user.press(getByRole("button", { name: "Scanner" }));
    await waitFor(() => {
      expect(getByRole("button", { name: "Créer un brouillon" })).toBeOnTheScreen();
    });
    await user.press(getByRole("button", { name: "Créer un brouillon" }));

    await waitFor(() => {
      expect(getByText("Un brouillon existe déjà pour ce reçu.")).toBeOnTheScreen();
    });
  });
});

// --- Task 11: search, filters, tags, retention, pagination -----------------

it("sends the search query when 'Rechercher' is pressed", async () => {
  const user = userEvent.setup();
  const { getByLabelText, getByRole } = await renderScreen();

  await waitFor(() => {
    expect(mockedFetch).toHaveBeenCalledWith({ page: 1 });
  });
  await user.type(getByLabelText("Rechercher un fichier ou une étiquette…"), "facture");
  await user.press(getByRole("button", { name: "Rechercher" }));

  await waitFor(() => {
    expect(mockedFetch).toHaveBeenLastCalledWith({ q: "facture", page: 1 });
  });
});

it("filters by retention when the 'Rétention' chip is pressed", async () => {
  mockedFetch.mockResolvedValue(page([document()]));
  const user = userEvent.setup();
  const { getByRole } = await renderScreen();

  await waitFor(() => {
    expect(mockedFetch).toHaveBeenCalledWith({ page: 1 });
  });
  await user.press(getByRole("button", { name: "Rétention" }));

  await waitFor(() => {
    expect(mockedFetch).toHaveBeenLastCalledWith({ retention: true, page: 1 });
  });
});

it("shows tag filter chips for the loaded tags and filters on press", async () => {
  mockedFetch.mockResolvedValue(
    page([document({ tags: ["Facture", "Impôts"] }), document({ id: "doc-2" })]),
  );
  const user = userEvent.setup();
  const { getByRole } = await renderScreen();

  await waitFor(() => {
    expect(getByRole("button", { name: "Filtrer par l'étiquette Facture" })).toBeOnTheScreen();
  });
  await user.press(getByRole("button", { name: "Filtrer par l'étiquette Facture" }));

  await waitFor(() => {
    expect(mockedFetch).toHaveBeenLastCalledWith({ tags: ["Facture"], page: 1 });
  });
});

it("adds a tag to a document from the per-card input", async () => {
  mockedFetch.mockResolvedValue(page([document()]));
  mockedAddTag.mockResolvedValue(document({ tags: ["facture"] }));
  const user = userEvent.setup();
  const { getByLabelText, getByRole } = await renderScreen();

  await waitFor(() => {
    expect(getByLabelText("Nouvelle étiquette…")).toBeOnTheScreen();
  });
  await user.type(getByLabelText("Nouvelle étiquette…"), "facture");
  await user.press(getByRole("button", { name: "Ajouter l'étiquette" }));

  await waitFor(() => {
    expect(mockedAddTag).toHaveBeenCalledWith("doc-1", "facture");
  });
});

it("removes a tag when its chip is pressed", async () => {
  mockedFetch.mockResolvedValue(page([document({ tags: ["facture"] })]));
  mockedRemoveTag.mockResolvedValue(document());
  const user = userEvent.setup();
  const { getByRole } = await renderScreen();

  await waitFor(() => {
    expect(getByRole("button", { name: "Retirer l'étiquette facture" })).toBeOnTheScreen();
  });
  await user.press(getByRole("button", { name: "Retirer l'étiquette facture" }));

  await waitFor(() => {
    expect(mockedRemoveTag).toHaveBeenCalledWith("doc-1", "facture");
  });
});

it("toggles the retention flag from the per-card switch", async () => {
  mockedFetch.mockResolvedValue(page([document()]));
  mockedUpdateRetention.mockResolvedValue(document({ retention: true }));
  const user = userEvent.setup();
  const { getByRole } = await renderScreen();

  const retentionSwitch = await waitFor(() => getByRole("switch", { name: "Rétention" }));
  await user.press(retentionSwitch);

  await waitFor(() => {
    expect(mockedUpdateRetention).toHaveBeenCalledWith("doc-1", true);
  });
});

it("shows a French error when the tag limit is reached", async () => {
  mockedFetch.mockResolvedValue(page([document()]));
  mockedAddTag.mockRejectedValue(
    new ApiRequestError(422, "document_tag_limit", "A document carries at most 20 tags."),
  );
  const user = userEvent.setup();
  const { getByLabelText, getByRole, getByText } = await renderScreen();

  await waitFor(() => {
    expect(getByLabelText("Nouvelle étiquette…")).toBeOnTheScreen();
  });
  await user.type(getByLabelText("Nouvelle étiquette…"), "encore-une");
  await user.press(getByRole("button", { name: "Ajouter l'étiquette" }));

  await waitFor(() => {
    expect(getByText("Ce reçu porte déjà 20 étiquettes.")).toBeOnTheScreen();
  });
});

it("loads the next page when 'Charger plus' is pressed", async () => {
  mockedFetch.mockResolvedValueOnce(
    page([document(), document({ id: "doc-2" })], {
      total: 3,
      totalPages: 2,
    }),
  );
  const user = userEvent.setup();
  const { findByRole } = await renderScreen();

  const loadMore = await findByRole("button", { name: "Charger plus" });
  mockedFetch.mockResolvedValueOnce(
    page([document({ id: "doc-3" })], { page: 2, total: 3, totalPages: 2 }),
  );
  await user.press(loadMore);

  await waitFor(() => {
    expect(mockedFetch).toHaveBeenLastCalledWith({ page: 2 });
  });
});
