/** ReceiptsScreen tests: list, scan result with matches, attach, upload flow. */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, userEvent, waitFor } from "@testing-library/react-native";
import * as ImagePicker from "expo-image-picker";
import { fetchDocuments, uploadDocument } from "../api/documents";
import { attachReceipt, scanReceipt } from "../api/receipts";
import type { DocumentItem, ReceiptScan, Transaction } from "../api/types";
import { ReceiptsScreen } from "../screens/receipts/ReceiptsScreen";
import { ThemeProvider } from "../theme/ThemeProvider";

jest.mock("expo-image-picker", () => ({
  launchImageLibraryAsync: jest.fn(),
}));

jest.mock("../api/documents", () => ({
  fetchDocuments: jest.fn(),
  uploadDocument: jest.fn(),
  deleteDocument: jest.fn(),
}));

jest.mock("../api/receipts", () => ({
  scanReceipt: jest.fn(),
  fetchLastScan: jest.fn(),
  attachReceipt: jest.fn(),
}));

const mockedPick = jest.mocked(ImagePicker.launchImageLibraryAsync);
const mockedFetch = jest.mocked(fetchDocuments);
const mockedUpload = jest.mocked(uploadDocument);
const mockedScan = jest.mocked(scanReceipt);
const mockedAttach = jest.mocked(attachReceipt);

function document(overrides: Partial<DocumentItem> = {}): DocumentItem {
  return {
    id: "doc-1",
    filename: "recu-monoprix.png",
    contentType: "image/png",
    size: 2048,
    sha256: "a".repeat(64),
    transactionId: null,
    uploadedAt: "2026-12-03T10:00:00Z",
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
    text: "MONOPRIX\nTOTAL 45.500",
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
    mockedFetch.mockResolvedValue([]);
  });

  it("shows the empty state when no receipt exists", async () => {
    const { getByText } = await renderScreen();
    await waitFor(() => {
      expect(getByText("Aucun reçu")).toBeOnTheScreen();
    });
    expect(getByText("Ajoutez une photo de reçu pour lancer l'OCR.")).toBeOnTheScreen();
  });

  it("lists documents with a scan action for images", async () => {
    mockedFetch.mockResolvedValue([document()]);
    const { getByText, getByRole } = await renderScreen();

    await waitFor(() => {
      expect(getByText("recu-monoprix.png")).toBeOnTheScreen();
    });
    expect(getByRole("button", { name: "Scanner" })).toBeOnTheScreen();
  });

  it("marks linked receipts and hides the scan action for PDFs", async () => {
    mockedFetch.mockResolvedValue([
      document({ id: "doc-linked", transactionId: "tx-1" }),
      document({ id: "doc-pdf", filename: "facture.pdf", contentType: "application/pdf" }),
    ]);
    const { getByText, queryByRole } = await renderScreen();

    await waitFor(() => {
      expect(getByText("Lié à une transaction")).toBeOnTheScreen();
    });
    expect(getByText("facture.pdf")).toBeOnTheScreen();
    expect(queryByRole("button", { name: "Scanner" })).toBeNull();
  });

  it("scans a receipt, shows parsed fields and links a suggested match", async () => {
    mockedFetch.mockResolvedValue([document()]);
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

    await user.press(getByRole("button", { name: "Lier · 45,500 TND" }));
    await waitFor(() => {
      expect(mockedAttach).toHaveBeenCalledWith("doc-1", "tx-1");
    });
    await waitFor(() => {
      expect(getByText("Reçu lié à la transaction.")).toBeOnTheScreen();
    });
  });

  it("shows the no-match hint when the scan finds nothing", async () => {
    mockedFetch.mockResolvedValue([document()]);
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
    mockedFetch.mockResolvedValue([uploaded]);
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
});
