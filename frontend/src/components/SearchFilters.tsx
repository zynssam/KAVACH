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
        {vocab.police_stations.map((st, idx) => (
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
        {vocab.crime_types.map((ct, idx) => (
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
        {vocab.years.map((yr, idx) => (
          <option key={idx} value={yr}>{yr}</option>
        ))}
      </select>

      {/* Reset Filters */}
      {(filters.police_station || filters.crime_type || filters.year) && (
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
