import React, { useState, useEffect } from 'react';
import { 
  FileText, 
  MapPin, 
  UserCheck, 
  Compass, 
  Download, 
  Clock, 
  Users, 
  Database,
  CheckCircle,
  HelpCircle,
  FileDown
} from 'lucide-react';
import { SearchContext, CaseRecord, TimelineMilestone } from '../types';
import { getCaseTimeline, exportCasePDFUrl, exportCaseExcelUrl } from '../services/api';

interface CaseDetailsCardProps {
  context: SearchContext | null;
  focusedCaseId: string | null;
  caseRecord: CaseRecord | null;
  onTimelineTrigger: (caseId: string) => void;
}

export const CaseDetailsCard: React.FC<CaseDetailsCardProps> = ({
  context,
  focusedCaseId,
  caseRecord,
  onTimelineTrigger
}) => {
  const [activeTab, setActiveTab] = useState<'info' | 'suspects' | 'evidence' | 'timeline'>('info');
  const [timeline, setTimeline] = useState<TimelineMilestone[]>([]);
  const [loadingTimeline, setLoadingTimeline] = useState(false);

  useEffect(() => {
    if (!focusedCaseId) return;

    const fetchTimeline = async () => {
      setLoadingTimeline(true);
      try {
        const data = await getCaseTimeline(focusedCaseId);
        setTimeline(data.timeline);
      } catch (err) {
        console.error("Failed to load case timeline", err);
      } finally {
        setLoadingTimeline(false);
      }
    };

    fetchTimeline();
    setActiveTab('info'); // Reset to info tab when case changes
  }, [focusedCaseId]);

  // Mock suspects list (since it's not in the Excel sheet, we build high-fidelity mocks)
  const mockSuspects = [
    { name: "Raghu A. (Alias: Kariya)", age: 34, status: "Under Custody", arrestDate: "2019-04-12", role: "Primary suspect in burglary cases" },
    { name: "Vinod Kumar", age: 29, status: "Absconding", arrestDate: "N/A", role: "Co-accused, vehicle driver" }
  ];

  // Mock evidence logs
  const mockEvidence = [
    { item: "CCTV Footage Log (Jayanagar Road 4)", category: "Digital", date: "2019-04-03", status: "Verified & Catalogued" },
    { item: "Latent Fingerprints on glass window", category: "Physical", date: "2019-04-03", status: "Forensics Analysis Done" },
    { item: "Recovered Iron Crowbar", category: "Weapon", date: "2019-04-05", status: "Forensics Match Positive" }
  ];

  const handleDownloadPDF = () => {
    if (focusedCaseId) {
      window.open(exportCasePDFUrl(focusedCaseId), '_blank');
    }
  };

  const handleDownloadExcel = () => {
    if (focusedCaseId) {
      window.open(exportCaseExcelUrl(focusedCaseId), '_blank');
    }
  };

  return (
    <div className="flex flex-col h-full bg-slate-900 border-l border-slate-800 text-slate-100 font-sans">
      
      {/* 1. NLU Session Search Context Banner */}
      <div className="p-4 border-b border-slate-800 bg-slate-950/40">
        <h3 className="text-xs font-bold uppercase tracking-wider text-police-400 mb-2 flex items-center space-x-1.5">
          <Database className="w-3.5 h-3.5" />
          <span>Active Search Context</span>
        </h3>
        
        {context ? (
          <div className="flex flex-wrap gap-1.5 mt-2">
            {context.crime_type && (
              <span className="px-2 py-0.5 rounded bg-police-950 text-police-300 border border-police-500/20 text-[10px] font-medium uppercase">
                📂 Type: {context.crime_type}
              </span>
            )}
            {context.police_station && (
              <span className="px-2 py-0.5 rounded bg-police-950 text-police-300 border border-police-500/20 text-[10px] font-medium">
                📍 Station: {context.police_station}
              </span>
            )}
            {context.year && (
              <span className="px-2 py-0.5 rounded bg-police-950 text-police-300 border border-police-500/20 text-[10px] font-medium">
                📅 Year: {context.year}
              </span>
            )}
            {context.place_text && (
              <span className="px-2 py-0.5 rounded bg-police-950 text-police-300 border border-police-500/20 text-[10px] font-medium">
                🔍 Near: {context.place_text}
              </span>
            )}
            {context.case_id && (
              <span className="px-2 py-0.5 rounded bg-police-950 text-police-300 border border-police-500/20 text-[10px] font-mono font-bold">
                🗂️ Case: {context.case_id}
              </span>
            )}
            {!context.crime_type && !context.police_station && !context.year && !context.place_text && !context.case_id && (
              <span className="text-[11px] text-slate-500 italic">No search filters active in session memory.</span>
            )}
          </div>
        ) : (
          <span className="text-[11px] text-slate-500 italic">No active session context.</span>
        )}
      </div>

      {/* 2. Main Case details display */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {focusedCaseId && caseRecord ? (
          <div className="space-y-4">
            
            {/* Header Title */}
            <div>
              <div className="flex items-center space-x-2 text-[10px] text-police-400 font-mono font-bold">
                <FileText className="w-3.5 h-3.5" />
                <span>FIR CASE FILE</span>
              </div>
              <h2 className="text-base font-extrabold text-slate-100 font-mono mt-0.5 leading-tight select-all">
                {caseRecord.Case_ID}
              </h2>
              <div className="flex items-center space-x-2 mt-1">
                <span className="px-2 py-0.5 rounded text-[10px] font-bold uppercase bg-rose-950 text-rose-300 border border-rose-500/20">
                  {caseRecord.Type}
                </span>
                <span className="text-xs text-slate-400">
                  {caseRecord["Police Station"]} Station
                </span>
              </div>
            </div>

            {/* Sub Tabs */}
            <div className="flex border-b border-slate-800 text-xs">
              <button
                onClick={() => setActiveTab('info')}
                className={`flex-1 pb-2 font-semibold transition-colors cursor-pointer text-center ${activeTab === 'info' ? 'text-police-400 border-b-2 border-police-500' : 'text-slate-500 hover:text-slate-300'}`}
              >
                Metadata
              </button>
              <button
                onClick={() => setActiveTab('suspects')}
                className={`flex-1 pb-2 font-semibold transition-colors cursor-pointer text-center ${activeTab === 'suspects' ? 'text-police-400 border-b-2 border-police-500' : 'text-slate-500 hover:text-slate-300'}`}
              >
                Suspects
              </button>
              <button
                onClick={() => setActiveTab('evidence')}
                className={`flex-1 pb-2 font-semibold transition-colors cursor-pointer text-center ${activeTab === 'evidence' ? 'text-police-400 border-b-2 border-police-500' : 'text-slate-500 hover:text-slate-300'}`}
              >
                Evidence
              </button>
              <button
                onClick={() => setActiveTab('timeline')}
                className={`flex-1 pb-2 font-semibold transition-colors cursor-pointer text-center ${activeTab === 'timeline' ? 'text-police-400 border-b-2 border-police-500' : 'text-slate-500 hover:text-slate-300'}`}
              >
                Timeline
              </button>
            </div>

            {/* Content Tabs */}
            <div className="pt-2 text-xs">
              {activeTab === 'info' && (
                <div className="space-y-4">
                  {/* Basic Metadata Info */}
                  <div className="grid grid-cols-2 gap-3 p-3 rounded-xl bg-slate-950/40 border border-slate-800/80">
                    <div>
                      <div className="text-[10px] text-slate-500 uppercase font-semibold">Incident Date</div>
                      <div className="text-slate-200 mt-0.5 font-medium">{caseRecord.Date_parsed || caseRecord.Date || "N/A"}</div>
                    </div>
                    <div>
                      <div className="text-[10px] text-slate-500 uppercase font-semibold">Incident Time</div>
                      <div className="text-slate-200 mt-0.5 font-medium">{caseRecord.Time_parsed || caseRecord.Time || "N/A"}</div>
                    </div>
                    <div>
                      <div className="text-[10px] text-slate-500 uppercase font-semibold">Year</div>
                      <div className="text-slate-200 mt-0.5 font-medium">{caseRecord.Year || "N/A"}</div>
                    </div>
                    <div>
                      <div className="text-[10px] text-slate-500 uppercase font-semibold">Jurisdiction</div>
                      <div className="text-slate-200 mt-0.5 font-medium">{caseRecord["Police Station"]}</div>
                    </div>
                    <div className="col-span-2">
                      <div className="text-[10px] text-slate-500 uppercase font-semibold">Place of Occurrence</div>
                      <div className="text-slate-200 mt-0.5 flex items-start space-x-1">
                        <MapPin className="w-3.5 h-3.5 text-rose-500 flex-shrink-0 mt-0.5" />
                        <span className="leading-relaxed">{caseRecord.Place || "N/A"}</span>
                      </div>
                    </div>
                  </div>

                  {/* Mock Coordinates Mapping Map Box */}
                  {caseRecord.Latitude && caseRecord.Longitude && (
                    <div className="p-3 bg-slate-950/60 border border-slate-800 rounded-xl space-y-2">
                      <div className="flex items-center justify-between">
                        <span className="text-[10px] text-slate-500 uppercase font-semibold">Geographical Coordinate mapping</span>
                        <span className="text-[9px] font-mono text-slate-400">GPS Locked</span>
                      </div>
                      
                      {/* Interactive map card mockup */}
                      <div className="h-28 w-full bg-slate-900 border border-slate-800 rounded-lg overflow-hidden relative flex items-center justify-center">
                        {/* Canvas Grid Background */}
                        <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_center,#1e293b,transparent)] opacity-40"></div>
                        <div className="absolute inset-0 grid grid-cols-6 grid-rows-3 gap-0 border border-slate-800/40 opacity-20">
                          {Array.from({ length: 18 }).map((_, i) => (
                            <div key={i} className="border border-slate-700/20"></div>
                          ))}
                        </div>
                        
                        {/* Center Pin Indicator */}
                        <div className="relative z-10 flex flex-col items-center">
                          <MapPin className="w-6 h-6 text-rose-500 animate-bounce" />
                          <div className="w-1.5 h-1.5 bg-rose-500/40 border border-rose-500 rounded-full scale-x-150 animate-ping"></div>
                        </div>
                        
                        {/* Compass overlay */}
                        <div className="absolute top-2 right-2 p-1 rounded bg-slate-950/80 border border-slate-800">
                          <Compass className="w-4 h-4 text-police-400 animate-spin-slow" />
                        </div>
                      </div>

                      <div className="flex justify-between items-center text-[10px] text-slate-500 font-mono">
                        <span>Lat: {caseRecord.Latitude.toFixed(6)}</span>
                        <span>Lng: {caseRecord.Longitude.toFixed(6)}</span>
                      </div>
                    </div>
                  )}

                  {/* Mock Officer Assigned Info Card */}
                  <div className="p-3 border border-slate-800 bg-slate-950/20 rounded-xl space-y-2">
                    <h4 className="text-[10px] text-slate-500 uppercase font-semibold flex items-center space-x-1">
                      <UserCheck className="w-3.5 h-3.5 text-police-400" />
                      <span>Investigating Officer Assignment</span>
                    </h4>
                    <div className="flex items-center space-x-3">
                      <div className="w-9 h-9 rounded-full bg-police-950 border border-police-500/20 flex items-center justify-center font-bold text-police-400">
                        SK
                      </div>
                      <div>
                        <div className="font-semibold text-slate-200">SI Kumarappa G.</div>
                        <div className="text-[10px] text-slate-400">ID: KSP-SI-14922 | South Bengaluru</div>
                      </div>
                    </div>
                  </div>

                  {/* Downloader triggers */}
                  <div className="grid grid-cols-2 gap-2">
                    <button
                      onClick={handleDownloadPDF}
                      className="flex items-center justify-center space-x-1 px-3 py-2 bg-slate-950 border border-slate-800 hover:border-police-500/40 rounded-lg text-xs font-semibold cursor-pointer text-slate-300 hover:text-white transition-colors"
                    >
                      <FileDown className="w-4 h-4 text-amber-500" />
                      <span>Download PDF</span>
                    </button>
                    <button
                      onClick={handleDownloadExcel}
                      className="flex items-center justify-center space-x-1 px-3 py-2 bg-slate-950 border border-slate-800 hover:border-police-500/40 rounded-lg text-xs font-semibold cursor-pointer text-slate-300 hover:text-white transition-colors"
                    >
                      <Download className="w-4 h-4 text-emerald-500" />
                      <span>Export Excel</span>
                    </button>
                  </div>
                </div>
              )}

              {activeTab === 'suspects' && (
                <div className="space-y-3">
                  <div className="text-[10px] text-slate-400 uppercase font-semibold mb-1">
                    Suspect profiles linked to Case
                  </div>
                  {mockSuspects.map((s, idx) => (
                    <div key={idx} className="p-3 border border-slate-800/80 bg-slate-950/20 rounded-xl space-y-1">
                      <div className="flex items-center justify-between">
                        <span className="font-bold text-slate-200">{s.name}</span>
                        <span className={`px-1.5 py-0.5 rounded text-[9px] font-bold uppercase ${s.status === 'Under Custody' ? 'bg-emerald-950 text-emerald-400' : 'bg-amber-950 text-amber-400'}`}>
                          {s.status}
                        </span>
                      </div>
                      <div className="text-[10px] text-slate-400 leading-normal">{s.role}</div>
                      <div className="text-[9px] text-slate-500 font-mono mt-1">Arrest Date / File: {s.arrestDate}</div>
                    </div>
                  ))}
                </div>
              )}

              {activeTab === 'evidence' && (
                <div className="space-y-3">
                  <div className="text-[10px] text-slate-400 uppercase font-semibold mb-1">
                    Evidence ledger (South Bengaluru Lab)
                  </div>
                  {mockEvidence.map((e, idx) => (
                    <div key={idx} className="p-3 border border-slate-800/80 bg-slate-950/20 rounded-xl space-y-1">
                      <div className="flex items-center justify-between">
                        <span className="font-bold text-slate-200">{e.item}</span>
                        <span className="px-1.5 py-0.5 rounded text-[8px] bg-slate-800 text-slate-400 uppercase font-mono">
                          {e.category}
                        </span>
                      </div>
                      <div className="flex items-center justify-between text-[9px] text-slate-500 mt-1">
                        <span>Recovery Date: {e.date}</span>
                        <span className="text-emerald-500 font-medium">✓ {e.status}</span>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {activeTab === 'timeline' && (
                <div className="space-y-4">
                  {loadingTimeline ? (
                    <div className="flex flex-col items-center justify-center py-8 space-y-2">
                      <div className="w-5 h-5 border-2 border-police-500 border-t-transparent rounded-full animate-spin"></div>
                      <span className="text-xs text-slate-500 font-mono">Loading timeline milestones...</span>
                    </div>
                  ) : timeline.length === 0 ? (
                    <div className="text-slate-500 text-center py-4 italic">No timeline checkpoints loaded.</div>
                  ) : (
                    <div className="relative border-l border-slate-800 pl-4 ml-2 space-y-5">
                      {timeline.map((checkpoint, idx) => (
                        <div key={idx} className="relative">
                          {/* Left node dot */}
                          <span className={`absolute -left-[21px] top-1 flex items-center justify-center w-3 h-3 rounded-full border-2 ${checkpoint.completed ? 'bg-emerald-500 border-emerald-500 shadow-[0_0_8px_#10b981]' : 'bg-slate-900 border-slate-700'}`}></span>
                          
                          <div>
                            <div className="flex items-center justify-between">
                              <span className={`font-bold text-xs ${checkpoint.completed ? 'text-slate-200' : 'text-slate-400'}`}>
                                {checkpoint.status}
                              </span>
                              <span className="text-[10px] text-slate-500">{checkpoint.date}</span>
                            </div>
                            <p className="text-[11px] text-slate-400 mt-0.5 leading-relaxed">
                              {checkpoint.description}
                            </p>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>

          </div>
        ) : (
          /* Empty/Welcome detailed side drawer state */
          <div className="flex flex-col items-center justify-center text-center h-full text-slate-500 font-sans py-20 px-6 space-y-4">
            <div className="w-16 h-16 rounded-2xl bg-slate-950 border border-slate-800 flex items-center justify-center text-slate-700">
              <FileText className="w-8 h-8" />
            </div>
            <div>
              <h4 className="text-sm font-semibold text-slate-400">No FIR Selected</h4>
              <p className="text-xs text-slate-500 mt-1 leading-relaxed max-w-[240px]">
                Click on any blue Case ID badge in chat or search for a specific case file to view investigation logs here.
              </p>
            </div>
          </div>
        )}
      </div>
      
    </div>
  );
};
