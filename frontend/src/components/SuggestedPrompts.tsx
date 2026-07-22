import React from 'react';
import { 
  ShieldAlert, 
  Search, 
  Map, 
  TrendingUp, 
  FileText, 
  Users, 
  FileSpreadsheet 
} from 'lucide-react';

interface SuggestedPromptsProps {
  onSelect: (prompt: string) => void;
}

interface PromptCard {
  title: string;
  description: string;
  query: string;
  icon: React.ReactNode;
}

export const SuggestedPrompts: React.FC<SuggestedPromptsProps> = ({ onSelect }) => {
  const prompts: PromptCard[] = [
    {
      title: "Show Theft Cases",
      description: "Lists theft crimes recorded in the database.",
      query: "show theft cases",
      icon: <ShieldAlert className="w-5 h-5 text-amber-500" />
    },
    {
      title: "Find FIR by Case ID",
      description: "Search specific case record. Enter case ID.",
      query: "find case KSP/SB/2016/00100",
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
      query: "summarize case KSP/SB/2017/00025",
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

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-4 max-w-4xl w-full px-4">
      {prompts.map((p, idx) => (
        <button
          key={idx}
          onClick={() => onSelect(p.query)}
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
      ))}
    </div>
  );
};
