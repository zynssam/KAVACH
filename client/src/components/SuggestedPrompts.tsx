import React, { useEffect, useRef, useState } from 'react';
import {
  ShieldAlert,
  Search,
  Map,
  TrendingUp,
  FileText,
  Users,
  FileSpreadsheet,
  Loader2
} from 'lucide-react';
import { searchCases, CaseSearchResult } from '../services/api';

interface SuggestedPromptsProps {
  onSelect: (prompt: string) => void;
}

interface PromptCard {
  title: string;
  description: string;
  query: string;
  icon: React.ReactNode;
}

const CASE_ID_CARD_TITLE = "Find FIR by Case ID";

// Searchable dropdown for picking a case, instead of the officer having to
// already know/type an exact case number. A plain <select> isn't viable here
// -- this dataset has ~9,200 records -- so this is a live-filtered typeahead
// against the new /api/v1/cases/search endpoint instead.
const CaseIdPicker: React.FC<{
  onPick: (query: string) => void;
  onClose: () => void;
}> = ({ onPick, onClose }) => {
  const [term, setTerm] = useState('');
  const [results, setResults] = useState<CaseSearchResult[]>([]);
  const [totalMatches, setTotalMatches] = useState(0);
  const [loading, setLoading] = useState(true);
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  // Debounced search -- fires once on open (empty term -> most recent cases)
  // and again 250ms after the officer stops typing.
  useEffect(() => {
    setLoading(true);
    if (debounceRef.current) clearTimeout(debounceRef.current);
    debounceRef.current = setTimeout(async () => {
      try {
        const data = await searchCases(term, 25);
        setResults(data.results);
        setTotalMatches(data.total_matches);
      } catch (err) {
        console.error('Case search failed:', err);
        setResults([]);
        setTotalMatches(0);
      } finally {
        setLoading(false);
      }
    }, 250);
    return () => {
      if (debounceRef.current) clearTimeout(debounceRef.current);
    };
  }, [term]);

  // Close on outside click, same as any dropdown/popover.
  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        onClose();
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, [onClose]);

  return (
    <div
      ref={containerRef}
      className="flex flex-col p-4 rounded-xl border border-police-500/40 bg-slate-900/90 shadow-[0_0_20px_rgba(71,91,176,0.15)] font-sans"
    >
      <div className="flex items-center gap-2 mb-3">
        <div className="p-2 rounded-lg bg-slate-950 border border-slate-800">
          <Search className="w-5 h-5 text-blue-500" />
        </div>
        <div>
          <h3 className="text-sm font-semibold text-slate-200">{CASE_ID_CARD_TITLE}</h3>
          <p className="text-xs text-slate-400">Type a case number, station, or crime type to filter.</p>
        </div>
      </div>

      <input
        autoFocus
        value={term}
        onChange={(e) => setTerm(e.target.value)}
        placeholder="e.g. KSP/SB/2017, Banashankari, Robbery..."
        className="w-full px-3 py-2 mb-2 rounded-lg bg-slate-950 border border-slate-800 text-sm text-slate-200 placeholder-slate-500 focus:outline-none focus:border-police-500/60"
      />

      <div className="max-h-64 overflow-y-auto rounded-lg border border-slate-800/70 divide-y divide-slate-800/70">
        {loading ? (
          <div className="flex items-center justify-center gap-2 py-6 text-slate-500 text-xs">
            <Loader2 className="w-4 h-4 animate-spin" /> Searching...
          </div>
        ) : results.length === 0 ? (
          <div className="py-6 text-center text-slate-500 text-xs">No matching cases found.</div>
        ) : (
          results.map((r) => (
            <button
              key={r.case_id}
              onClick={() => onPick(`find case ${r.case_id}`)}
              className="w-full text-left px-3 py-2 hover:bg-slate-800/60 transition-colors cursor-pointer"
            >
              <div className="text-xs font-semibold text-slate-200">{r.case_id}</div>
              <div className="text-[11px] text-slate-400">
                {r.crime_type} &bull; {r.police_station} &bull; {r.date}
              </div>
            </button>
          ))
        )}
      </div>

      {!loading && totalMatches > results.length && (
        <p className="text-[11px] text-slate-500 mt-2">
          Showing {results.length} of {totalMatches} matches &mdash; keep typing to narrow it down.
        </p>
      )}
    </div>
  );
};

export const SuggestedPrompts: React.FC<SuggestedPromptsProps> = ({ onSelect }) => {
  const [pickerOpen, setPickerOpen] = useState(false);

  const prompts: PromptCard[] = [
    {
      title: "Show Theft Cases",
      description: "Lists theft crimes recorded in the database.",
      query: "show theft cases",
      icon: <ShieldAlert className="w-5 h-5 text-amber-500" />
    },
    {
      title: CASE_ID_CARD_TITLE,
      description: "Search specific case record, or browse the list.",
      query: "find case KSP/SB/2016/00225",
      icon: <Search className="w-5 h-5 text-blue-500" />
    },
    {
      title: "Crime Hotspots Analysis",
      description: "Identifies top police stations with highest counts.",
      query: "show crime hotspots",
      icon: <Map className="w-5 h-5 text-rose-500" />
    },
    {
      title: "Crime Trends over Time",
      description: "Displays annual crime trajectory over time.",
      query: "show crime trends",
      icon: <TrendingUp className="w-5 h-5 text-emerald-500" />
    },
    {
      title: "Summarize a Specific FIR",
      description: "Provides key details & investigation notes.",
      query: "summarize case KSP/SB/2017/00083",
      icon: <FileText className="w-5 h-5 text-purple-500" />
    },
    {
      title: "Search Officer assignment",
      description: "Check assigned officers (Mock connection state).",
      query: "who is investigating this case?",
      icon: <Users className="w-5 h-5 text-cyan-500" />
    },
    {
      title: "Generate Crime Report",
      description: "Compile database findings into export formats.",
      query: "generate report for robbery cases",
      icon: <FileSpreadsheet className="w-5 h-5 text-teal-500" />
    }
  ];

  const handleCardClick = (p: PromptCard) => {
    if (p.title === CASE_ID_CARD_TITLE) {
      setPickerOpen(true);
      return;
    }
    onSelect(p.query);
  };

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-4 max-w-4xl w-full px-4">
      {prompts.map((p, idx) =>
        p.title === CASE_ID_CARD_TITLE && pickerOpen ? (
          <div key={idx} className="sm:col-span-2 md:col-span-3">
            <CaseIdPicker
              onPick={(query) => {
                setPickerOpen(false);
                onSelect(query);
              }}
              onClose={() => setPickerOpen(false)}
            />
          </div>
        ) : (
          <button
            key={idx}
            onClick={() => handleCardClick(p)}
            className="flex flex-col items-start text-left p-4 rounded-xl border border-slate-800/80 bg-slate-900/40 hover:bg-slate-900/90 hover:border-police-500/50 hover:shadow-[0_0_15px_rgba(71,91,176,0.15)] transition-all duration-300 group cursor-pointer"
          >
            <div className="p-2 rounded-lg bg-slate-950 border border-slate-800 group-hover:border-police-500/30 transition-all duration-300 mb-3">
              {p.icon}
            </div>
            <h3 className="text-sm font-semibold text-slate-200 group-hover:text-white font-sans transition-colors duration-200">
              {p.title}
            </h3>
            <p className="text-xs text-slate-400 mt-1 font-sans leading-relaxed">
              {p.description}
            </p>
          </button>
        )
      )}
    </div>
  );
};