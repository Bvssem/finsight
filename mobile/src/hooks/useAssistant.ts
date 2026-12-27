/** TanStack Query hook for the financial assistant (Task 8). */
import { useMutation } from "@tanstack/react-query";
import { askAssistant } from "../api/assistant";
import type { AssistantAnswer, AssistantAskRequest } from "../api/types";

/**
 * Sends one structured question. The chat state (message list) lives in
 * the screen; the mutation only transports the question and its answer.
 */
export function useAssistantAsk() {
  return useMutation<AssistantAnswer, Error, AssistantAskRequest>({
    mutationFn: (question: AssistantAskRequest) => askAssistant(question),
  });
}
