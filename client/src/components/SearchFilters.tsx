import React from 'react';
import { Filter, RotateCcw } from 'lucide-react';
import { Vocabulary, SearchContext } from '../types';

interface SearchFiltersProps {
  vocab: Vocabulary;
  filters: Partial<SearchContext>;
  onFilterChange: (filters: Partial<SearchContext>) => void;
  onReset: () => void;
}

export const SearchFilters: React.FC<SearchFiltersProps> = ({
  vocab,
  filters,
  onFilterChange,
  onReset
}) => {
  const handleSelect = (key: keyof SearchContext, value: string | number | null) => {
    onFilterChange({
      ...filters,
      [key]: value === "" ? null : value
    });
  };

  // Cross-filter each dropdown's options against the *other* two active
  // selections using the real (station, crime_type, year) combinations
  // present in the dataset. Previously each dropdown was populated from the
  // full global vocabulary independently, so users could (and regularly
  // did) build combinations -- e.g. a station that never recorded a given
  // crime type -- that were guaranteed to return "No matching records were
  // found" with no indication why. If `vocab.combinations` isn't available
  // yet (older backend, or still loading), fall back to the full list so
  // the dropdowns still work.
  const matchesOthers = (
    combo: { police_station: string; crime_type: string; year: number },
    exclude: 'police_station' | 'crime_type' | 'year'
  ) => {
    if (exclude !== 'police_station' && filters.police_station && combo.police_station !== filters.police_station) return false;
    if (exclude !== 'crime_type' && filters.crime_type && combo.crime_type !== filters.crime_type) return false;
    if (exclude !== 'year' && filters.year && combo.year !== filters.year) return false;
    return true;
  };

  const hasCombos = vocab.combinations && vocab.combinations.length > 0;

  const availableStations = hasCombos
    ? Array.from(new Set(
      vocab.combinations.filter(c => matchesOthers(c, 'police_station')).map(c => c.police_station)
    )).sort()
    : vocab.police_stations;

  const availableCrimeTypes = hasCombos
    ? Array.from(new Set(
      vocab.combinations.filter(c => matchesOthers(c, 'crime_type')).map(c => c.crime_type)
    )).sort()
    : vocab.crime_types;

  const availableYears = hasCombos
    ? Array.from(new Set(
      vocab.combinations.filter(c => matchesOthers(c, 'year')).map(c => c.year)
    )).sort((a, b) => a - b)
    : vocab.years;

  const withCurrentValue = <T,>(list: T[], current: T | null | undefined): T[] => {
    if (current !== null && current !== undefined && !list.includes(current)) {
      return [current, ...list];
    }
    return list;
  };

  const stationOptions = withCurrentValue(availableStations, filters.police_station);
  const crimeTypeOptions = withCurrentValue(availableCrimeTypes, filters.crime_type);
  const yearOptions = withCurrentValue(availableYears, filters.year);

  // Considers every filterable field on SearchContext, not just the three
  // shown as dropdowns here. Filters set via free-text chat (place_text,
  // date_from/date_to, status_filter, case_id, etc.) previously left the
  // Reset button hidden even though a filter was clearly active.
  // "intent" and "sort" are excluded: they aren't user-facing filters.
  const FILTERABLE_KEYS: (keyof SearchContext)[] = [
    'crime_type', 'police_station', 'year',
    'date_from', 'date_to', 'place_text', 'case_id', 'status_filter'
  ];
  const hasActiveFilters = FILTERABLE_KEYS.some((key) => {
    const value = filters[key];
    return value !== null && value !== undefined && value !== '';
  });

  return (
    <div className="flex flex-wrap items-center gap-3 py-3 px-4 bg-slate-900/40 border-b border-slate-800/80 font-sans">
      <div className="flex items-center space-x-1.5 text-xs font-semibold text-slate-400">
        <Filter className="w-3.5 h-3.5" />
        <span>Active Filters:</span>
      </div>

      {/* Police Station Dropdown */}
      <select
        value={filters.police_station || ""}
        onChange={(e) => handleSelect('police_station', e.target.value)}
        className="px-2.5 py-1.5 rounded-lg text-xs bg-slate-950 border border-slate-800 hover:border-slate-700 focus:border-police-500 text-slate-200 outline-none transition-all cursor-pointer"
      >
        <option value="">All Police Stations</option>
        {stationOptions.map((st, idx) => (
          <option key={idx} value={st}>{st}</option>
        ))}
      </select>

      {/* Crime Type Dropdown */}
      <select
        value={filters.crime_type || ""}
        onChange={(e) => handleSelect('crime_type', e.target.value)}
        className="px-2.5 py-1.5 rounded-lg text-xs bg-slate-950 border border-slate-800 hover:border-slate-700 focus:border-police-500 text-slate-200 outline-none transition-all cursor-pointer"
      >
        <option value="">All Crime Types</option>
        {crimeTypeOptions.map((ct, idx) => (
          <option key={idx} value={ct}>{ct}</option>
        ))}
      </select>

      {/* Year Dropdown */}
      <select
        value={filters.year || ""}
        onChange={(e) => handleSelect('year', e.target.value ? Number(e.target.value) : null)}
        className="px-2.5 py-1.5 rounded-lg text-xs bg-slate-950 border border-slate-800 hover:border-slate-700 focus:border-police-500 text-slate-200 outline-none transition-all cursor-pointer"
      >
        <option value="">All Years</option>
        {yearOptions.map((yr, idx) => (
          <option key={idx} value={yr}>{yr}</option>
        ))}
      </select>

      {/* Reset Filters */}
      {hasActiveFilters && (
        <button
          onClick={onReset}
          className="flex items-center space-x-1 px-2.5 py-1.5 text-xs text-rose-400 hover:text-rose-300 bg-rose-950/20 border border-rose-500/20 hover:border-rose-500/40 rounded-lg cursor-pointer transition-colors"
        >
          <RotateCcw className="w-3 h-3" />
          <span>Reset</span>
        </button>
      )}
    </div>
  );
};