import { useQuery } from "@tanstack/react-query";
import { queryKeys } from "../../services/queryKeys";
import { fetchGraphTopology, type FetchGraphTopologyOptions } from "../../services/queryResources";

export type GraphTopologyFilters = Pick<FetchGraphTopologyOptions, "layer" | "location" | "owner">;

export interface GraphTopologyQueryOptions {
  /** When false, no `/graph/full` request is made (#393). Defaults to true. */
  enabled?: boolean;
}

export const useGraphTopologyQuery = (
  filters: GraphTopologyFilters = {},
  { enabled = true }: GraphTopologyQueryOptions = {},
) =>
  useQuery({
    queryKey: queryKeys.graphTopology(filters),
    queryFn: ({ signal }) => fetchGraphTopology({ ...filters, signal }),
    refetchInterval: 30000,
    enabled,
  });
