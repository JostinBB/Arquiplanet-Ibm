import { useDeferredValue, useState } from "react";
import { useQuery } from "@tanstack/react-query";

import { api } from "../../shared/api";
import type { LocationSearchResult } from "../../shared/types";


type Props = {
  value: LocationSearchResult | null;
  onChange: (location: LocationSearchResult | null) => void;
};

export function LocationSearch({ value, onChange }: Props) {
  const [query, setQuery] = useState(value?.label ?? "");
  const deferredQuery = useDeferredValue(query.trim());
  const search = useQuery({
    queryKey: ["locations", "search", deferredQuery],
    queryFn: () => api.get<LocationSearchResult[]>(`/locations/search?q=${encodeURIComponent(deferredQuery)}`),
    enabled: deferredQuery.length >= 2 && deferredQuery !== value?.label,
  });

  return <div className="location-search">
    <label htmlFor="project-location">Ubicación</label>
    <input
      id="project-location"
      value={query}
      autoComplete="off"
      aria-describedby="location-help"
      onChange={(event) => {
        setQuery(event.target.value);
        if (event.target.value !== value?.label) onChange(null);
      }}
    />
    <small id="location-help">Busca una parroquia, ciudad o provincia del catálogo oficial.</small>
    <div className="location-results" aria-live="polite">
      {search.isFetching ? <span>Buscando ubicación…</span> : null}
      {search.data?.map((location) => <button
        key={location.id}
        type="button"
        onClick={() => { onChange(location); setQuery(location.label); }}
      >
        <strong>{location.name}</strong>
        <span>{location.canton} · {location.province}</span>
      </button>)}
      {search.data?.length === 0 ? <span>No encontramos coincidencias.</span> : null}
    </div>
  </div>;
}
