/** TanStack Query hooks for bank connections (links, sync, providers). */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  fetchBankLinks,
  fetchBankProviders,
  linkBankAccount,
  syncBankLink,
  unlinkBankAccount,
} from "../api/bank";

export const BANK_KEYS = {
  providers: ["bank", "providers"] as const,
  links: ["bank", "links"] as const,
};

export function useBankProviders() {
  return useQuery({
    queryKey: BANK_KEYS.providers,
    queryFn: fetchBankProviders,
    staleTime: Infinity,
  });
}

export function useBankLinks() {
  return useQuery({ queryKey: BANK_KEYS.links, queryFn: fetchBankLinks });
}

export function useLinkBankAccount() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ provider, accountId }: { provider: string; accountId: string }) =>
      linkBankAccount(provider, accountId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: BANK_KEYS.links });
    },
  });
}

export function useUnlinkBankAccount() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (linkId: string) => unlinkBankAccount(linkId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: BANK_KEYS.links });
    },
  });
}

export function useSyncBankLink() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (linkId: string) => syncBankLink(linkId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: BANK_KEYS.links });
      void queryClient.invalidateQueries({ queryKey: ["imports"] });
      void queryClient.invalidateQueries({ queryKey: ["transactions"] });
      void queryClient.invalidateQueries({ queryKey: ["stats"] });
    },
  });
}
