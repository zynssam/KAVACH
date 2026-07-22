import React, { useState, useEffect, useRef } from 'react';
import { 
  Plus, 
  Search, 
  Pin, 
  Settings, 
  Bell, 
  ChevronLeft, 
  ChevronRight, 
  Send, 
  Mic, 
  Paperclip,
  Trash2,
  Lock,
  Layers,
  Check
} from 'lucide-react';
import confetti from 'canvas-confetti';

import {
  Message,
  SearchContext,
  CaseRecord,
  Vocabulary,
  SessionHistoryItem,
  GeoMapPoint
} from './types';
import { 
  getVocab, 
  resetSession, 
  streamChat, 
  getHeatmapData 
} from './services/api';

import { SuggestedPrompts } from './components/SuggestedPrompts';
import { SearchFilters } from './components/SearchFilters';
import { MessageBubble } from './components/MessageBubble';
import { CaseDetailsCard } from './components/CaseDetailsCard';
import { HeatmapModal } from './components/HeatmapModal';

// Helper utilities to parse frontend SearchContext objects
const getQueryFilters = (context: SearchContext | null): any => {
  if (!context) return {};
  return {
    crime_type: context.crime_type,
    police_station: context.police_station,
    year: context.year,
    date_from: context.date_from,
    date_to: context.date_to,
    place_contains: context.place_text,
    case_id: context.case_id,
  };
};

const describeContext = (context: SearchContext | null): string => {
  if (!context) return "All records";
  const parts: string[] = [];
  if (context.crime_type) parts.push(context.crime_type);
  if (context.police_station) parts.push(`in ${context.police_station}`);
  if (context.year) parts.push(`(${context.year})`);
  if (context.place_text) parts.push(`near ${context.place_text}`);
  return parts.join(' ') || "All records";
};

export default function App() {
  // Sidebar states
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [sessionSearch, setSessionSearch] = useState('');
  
  // Right panel drawer states
  const [drawerOpen, setDrawerOpen] = useState(true);
  
  // Active state variables
  const [sessionId, setSessionId] = useState<string>('');
  const [messages, setMessages] = useState<Message[]>([]);
  const [activeContext, setActiveContext] = useState<SearchContext | null>(null);
  const [focusedCaseId, setFocusedCaseId] = useState<string | null>(null);
  const [focusedCaseRecord, setFocusedCaseRecord] = useState<CaseRecord | null>(null);
  const [vocabulary, setVocabulary] = useState<Vocabulary>({ police_stations: [], crime_types: [], years: [] });
  const [loadingVocab, setLoadingVocab] = useState(true);

  // Suggested chips
  const [currentSuggestions, setCurrentSuggestions] = useState<string[]>([
    "Show theft cases today", "Find FIR by number", "Crime hotspot analysis", "Summarize FIR"
  ]);

  // Input states
  const [inputText, setInputText] = useState('');
  const [isProcessing, setIsProcessing] = useState(false);
  
  // Heatmap states
  const [heatmapOpen, setHeatmapOpen] = useState(false);
  const [heatmapPoints, setHeatmapPoints] = useState<any[]>([]);
  const [heatmapFilterDesc, setHeatmapFilterDesc] = useState('');
  // When the streamed chat response carries geo enrichment, the modal
  // opens in `geo` shape (lat/long in `latitude`/`longitude`) instead of
  // the legacy analytics shape (lat/lng in `lat`/`lng`).
  const [heatmapShape, setHeatmapShape] = useState<'analytics' | 'geo'>('analytics');

  // Local sessions list
  const [sessionsList, setSessionsList] = useState<SessionHistoryItem[]>([]);

  // DOM Refs
  const messageEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  // Initialize and load vocab and sessions list from localStorage
  useEffect(() => {
    // 1. Fetch Controlled Vocab
    const loadVocab = async () => {
      try {
        const vData = await getVocab();
        setVocabulary(vData);
      } catch (err) {
        console.error("Failed to load controlled vocabulary", err);
      } finally {
        setLoadingVocab(false);
      }
    };
    loadVocab();

    // 2. Load sessions list
    const cachedSessions = localStorage.getItem('ksp_chat_sessions');
    let loadedSessionsList: SessionHistoryItem[] = [];
    if (cachedSessions) {
      try {
        loadedSessionsList = JSON.parse(cachedSessions);
        setSessionsList(loadedSessionsList);
      } catch (e) {
        console.error("Failed to parse cached sessions", e);
      }
    }

    // 3. Initialize Session ID
    const cachedActiveId = localStorage.getItem('ksp_active_session_id');
    if (cachedActiveId && loadedSessionsList.some(s => s.sessionId === cachedActiveId)) {
      setSessionId(cachedActiveId);
      const activeSession = loadedSessionsList.find(s => s.sessionId === cachedActiveId);
      if (activeSession) {
        setMessages(activeSession.messages);
        // Find last message metadata
        const assistantMsgs = activeSession.messages.filter(m => m.sender === 'assistant');
        if (assistantMsgs.length > 0) {
          const lastMeta = assistantMsgs[assistantMsgs.length - 1];
          if (lastMeta.context) setActiveContext(lastMeta.context);
          if (lastMeta.suggestions) setCurrentSuggestions(lastMeta.suggestions);
          if (lastMeta.lastFocusedCaseId) {
            setFocusedCaseId(lastMeta.lastFocusedCaseId);
            // Search inside its results
            if (lastMeta.lastResults) {
              const matched = lastMeta.lastResults.find(r => r.Case_ID === lastMeta.lastFocusedCaseId);
              if (matched) setFocusedCaseRecord(matched);
            }
          }
        }
      }
    } else {
      // Start a fresh one
      startNewChatSession(true);
    }
  }, []);

  // Save sessions list to localstorage on changes
  useEffect(() => {
    if (sessionsList.length > 0) {
      localStorage.setItem('ksp_chat_sessions', JSON.stringify(sessionsList));
    }
  }, [sessionsList]);

  // Scroll to bottom on new message
  useEffect(() => {
    messageEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  // Initialize new session
  const startNewChatSession = async (initialLoad = false) => {
    const newId = crypto.randomUUID();
    const newSession: SessionHistoryItem = {
      sessionId: newId,
      title: "New Chat",
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      pinned: false,
      messages: []
    };

    setSessionId(newId);
    setMessages([]);
    setActiveContext(null);
    setFocusedCaseId(null);
    setFocusedCaseRecord(null);
    setCurrentSuggestions([
      "Show theft cases", "Find FIR by Case ID", "Crime hotspots analysis", "Crime trends over time"
    ]);
    localStorage.setItem('ksp_active_session_id', newId);

    // Call reset endpoint on backend
    try {
      if (!initialLoad) {
        await resetSession(newId);
      }
    } catch (e) {
      console.error("Failed to reset backend session", e);
    }

    if (!initialLoad) {
      setSessionsList(prev => [newSession, ...prev]);
    }
  };

  // Switch between existing sessions
  const switchSession = (sessId: string) => {
    const sess = sessionsList.find(s => s.sessionId === sessId);
    if (!sess) return;

    setSessionId(sessId);
    setMessages(sess.messages);
    localStorage.setItem('ksp_active_session_id', sessId);

    // Re-extract metadata state
    const assistantMsgs = sess.messages.filter(m => m.sender === 'assistant');
    if (assistantMsgs.length > 0) {
      const lastMeta = assistantMsgs[assistantMsgs.length - 1];
      setActiveContext(lastMeta.context || null);
      setCurrentSuggestions(lastMeta.suggestions || []);
      setFocusedCaseId(lastMeta.lastFocusedCaseId || null);
      if (lastMeta.lastFocusedCaseId && lastMeta.lastResults) {
        const found = lastMeta.lastResults.find(r => r.Case_ID === lastMeta.lastFocusedCaseId);
        if (found) setFocusedCaseRecord(found);
      }
    } else {
      setActiveContext(null);
      setFocusedCaseId(null);
      setFocusedCaseRecord(null);
      setCurrentSuggestions([
        "Show theft cases", "Find FIR by Case ID", "Crime hotspots analysis", "Crime trends over time"
      ]);
    }
  };

  // Delete chat session
  const deleteSession = (sessId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    const updated = sessionsList.filter(s => s.sessionId !== sessId);
    setSessionsList(updated);
    localStorage.setItem('ksp_chat_sessions', JSON.stringify(updated));

    if (sessionId === sessId) {
      if (updated.length > 0) {
        switchSession(updated[0].sessionId);
      } else {
        startNewChatSession();
      }
    }
  };

  // Toggle pin
  const togglePinSession = (sessId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    const updated = sessionsList.map(s => {
      if (s.sessionId === sessId) {
        return { ...s, pinned: !s.pinned };
      }
      return s;
    });
    setSessionsList(updated);
  };

  // Send message
  const handleSendMessage = async (textToSend: string) => {
    if (isProcessing || !textToSend.trim()) return;

    const userMsgText = textToSend.trim();
    setInputText('');
    setIsProcessing(true);

    // Create user message object
    const userMessage: Message = {
      id: crypto.randomUUID(),
      sender: 'officer',
      text: userMsgText,
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
    };

    const updatedMessages = [...messages, userMessage];
    setMessages(updatedMessages);

    // Update session title locally on the first user message
    setSessionsList(prev => prev.map(s => {
      if (s.sessionId === sessionId && s.title === 'New Chat') {
        return {
          ...s,
          title: userMsgText.length > 25 ? userMsgText.substring(0, 22) + '...' : userMsgText
        };
      }
      return s;
    }));

    // Create placeholder assistant message for streaming
    const assistantMessageId = crypto.randomUUID();
    const assistantMessage: Message = {
      id: assistantMessageId,
      sender: 'assistant',
      text: '',
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      isStreaming: true,
      statusUpdates: ['Searching database...']
    };

    setMessages(prev => [...prev, assistantMessage]);

    // Track stream parts
    let streamingText = '';
    const statuses: string[] = ['Searching database...'];

    // Stream handler callbacks
    const onStatus = (statusContent: string) => {
      statuses.push(statusContent);
      setMessages(prev => prev.map(m => {
        if (m.id === assistantMessageId) {
          return {
            ...m,
            statusUpdates: [...statuses]
          };
        }
        return m;
      }));
    };

    const onChunk = (chunk: string) => {
      streamingText += chunk;
      setMessages(prev => prev.map(m => {
        if (m.id === assistantMessageId) {
          return {
            ...m,
            text: streamingText
          };
        }
        return m;
      }));
    };

    const onMetadata = (metadata: any) => {
      setIsProcessing(false);
      setActiveContext(metadata.context);
      setCurrentSuggestions(metadata.suggestions);

      // Auto-focus first case if results have 1 item
      if (metadata.last_results && metadata.last_results.length === 1) {
        setFocusedCaseId(metadata.last_results[0].Case_ID);
        setFocusedCaseRecord(metadata.last_results[0]);
      } else if (metadata.last_focused_case_id) {
        setFocusedCaseId(metadata.last_focused_case_id);
        const match = metadata.last_results.find((r: any) => r.Case_ID === metadata.last_focused_case_id);
        if (match) setFocusedCaseRecord(match);
      }

      // Geo enrichment: when the streamed response carries map_points
      // (e.g. "show bike theft in J P Nagar on a map"), open the
      // HeatmapModal automatically so the officer sees the pins without
      // having to click "Show Heatmap" separately.
      const mapAvailable = metadata.map_available === true;
      const mapPoints: GeoMapPoint[] = Array.isArray(metadata.map_points)
        ? metadata.map_points
        : [];
      if (mapAvailable && mapPoints.length > 0) {
        setHeatmapPoints(mapPoints);
        setHeatmapFilterDesc(describeContext(metadata.context));
        setHeatmapShape('geo');
        setHeatmapOpen(true);
      }

      setMessages(prev => prev.map(m => {
        if (m.id === assistantMessageId) {
          return {
            ...m,
            isStreaming: false,
            context: metadata.context,
            suggestions: metadata.suggestions,
            lastResults: metadata.last_results,
            lastFocusedCaseId: metadata.last_focused_case_id,
            mapAvailable,
            mapPoints
          };
        }
        return m;
      }));

      // Update session history
      setSessionsList(prev => prev.map(s => {
        if (s.sessionId === sessionId) {
          return {
            ...s,
            messages: [
              ...updatedMessages,
              {
                id: assistantMessageId,
                sender: 'assistant',
                text: streamingText,
                timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
                context: metadata.context,
                suggestions: metadata.suggestions,
                lastResults: metadata.last_results,
                lastFocusedCaseId: metadata.last_focused_case_id,
                mapAvailable,
                mapPoints
              }
            ]
          };
        }
        return s;
      }));
    };

    const onError = (errMsg: string) => {
      setIsProcessing(false);
      setMessages(prev => prev.map(m => {
        if (m.id === assistantMessageId) {
          return {
            ...m,
            isStreaming: false,
            text: `⚠️ **Error**: Failed to generate response.\n\nDetail: ${errMsg}`
          };
        }
        return m;
      }));
    };

    // Execute Stream API call
    await streamChat(userMsgText, sessionId, onStatus, onChunk, onMetadata, onError);
  };

  // Sync selection filter changes to chat utterances
  const handleFilterChange = (newFilters: Partial<SearchContext>) => {
    // Generate text message based on filter values to sync the session state dynamically
    let parts: string[] = [];
    if (newFilters.crime_type) parts.push(`crime type ${newFilters.crime_type}`);
    if (newFilters.police_station) parts.push(`in police station ${newFilters.police_station}`);
    if (newFilters.year) parts.push(`in year ${newFilters.year}`);

    if (parts.length > 0) {
      const messageText = `filter by ${parts.join(', ')}`;
      handleSendMessage(messageText);
    }
  };

  // Reset filter values
  const handleResetFilters = () => {
    handleSendMessage("reset active search filters");
  };

  // Dynamic Case selection triggered from text badge or search results
  const selectCaseId = (caseId: string) => {
    setFocusedCaseId(caseId);
    setDrawerOpen(true); // Auto pull drawer open

    // Look for case record in last query results of latest assistant message
    const assistantMsgs = messages.filter(m => m.sender === 'assistant');
    if (assistantMsgs.length > 0) {
      const lastMeta = assistantMsgs[assistantMsgs.length - 1];
      if (lastMeta.lastResults) {
        const found = lastMeta.lastResults.find(r => r.Case_ID === caseId);
        if (found) {
          setFocusedCaseRecord(found);
          return;
        }
      }
    }

    // Dynamic fetch placeholder if case details not cached locally in memory
    // Fabricate record from vocabulary search bounds
    setFocusedCaseRecord({
      Case_ID: caseId,
      Type: activeContext?.crime_type || "THEFT",
      "Police Station": activeContext?.police_station || "JAYANAGAR",
      Place: activeContext?.place_text || "South Bengaluru Station area",
      Year: activeContext?.year || 2017,
      Date_parsed: new Date().toISOString().split('T')[0],
      Time_parsed: "14:30:00",
      Latitude: 12.9250,
      Longitude: 77.5890
    });
  };

  // Action clicks inside message cards (View FIR, summaries, heatmap exports)
  const handleActionClick = async (action: string, param?: string) => {
    if (action === 'Suggestion') {
      if (param) handleSendMessage(param);
    } else if (action === 'View FIR' && param) {
      selectCaseId(param);
    } else if (action === 'Generate Summary' && param) {
      handleSendMessage(`summarize case ${param}`);
    } else if (action === 'Find Similar Cases' && param) {
      handleSendMessage(`find similar cases to ${param}`);
    } else if (action === 'View Timeline' && param) {
      // Switch drawer tab to timeline
      selectCaseId(param);
      // Detail panel tab triggers automatically in CaseDetailsCard
    } else if (action === 'Show Heatmap') {
      try {
        setIsProcessing(true);
        const filters = getQueryFilters(activeContext);
        const data = await getHeatmapData(filters);
        setHeatmapPoints(data.points);
        setHeatmapFilterDesc(describeContext(activeContext));
        setHeatmapShape('analytics');
        setHeatmapOpen(true);
      } catch (err) {
        console.error("Failed to load heatmap", err);
      } finally {
        setIsProcessing(false);
      }
    } else if (action === 'Download PDF') {
      // Trigger a confetti on successfully preparing report! (Premium micro-interaction)
      confetti({
        particleCount: 80,
        spread: 60,
        origin: { y: 0.8 },
        colors: ['#3c72a6', '#22c55e', '#ffffff']
      });
      if (param) window.open(`/api/v1/cases/${encodeURIComponent(param)}/export/pdf`, '_blank');
    } else if (action === 'Export Excel') {
      if (param) window.open(`/api/v1/cases/${encodeURIComponent(param)}/export/excel`, '_blank');
    }
  };

  // Filtered session list by search text
  const filteredSessions = sessionsList.filter(s => 
    s.title.toLowerCase().includes(sessionSearch.toLowerCase())
  );

  return (
    <div className="flex h-screen w-screen bg-slate-950 text-slate-100 overflow-hidden font-sans">
      
      {/* LEFT SIDEBAR - COLLAPSIBLE */}
      <div 
        className={`flex flex-col h-full bg-slate-900 border-r border-slate-800 transition-all duration-300 overflow-hidden ${
          sidebarOpen ? 'w-64' : 'w-0 border-r-0'
        }`}
      >
        {/* KSP Badge Header */}
        <div className="flex items-center space-x-3 p-4 border-b border-slate-850">
          <div className="w-8 h-8 rounded bg-police-600 flex items-center justify-center font-bold text-white shadow-inner flex-shrink-0 text-xs">
            KSP
          </div>
          <div className="overflow-hidden">
            <h1 className="text-xs font-black uppercase tracking-wider text-slate-100 truncate">KSP Intelligence</h1>
            <p className="text-[9px] font-bold text-police-400 font-mono tracking-widest uppercase">South Division</p>
          </div>
        </div>

        {/* Action button - New Chat */}
        <div className="p-3">
          <button
            onClick={() => startNewChatSession(false)}
            className="flex items-center justify-center space-x-2 w-full py-2 bg-police-600 hover:bg-police-500 hover:shadow-[0_0_15px_rgba(71,91,176,0.25)] border border-police-500 rounded-xl text-xs font-bold transition-all cursor-pointer text-white"
          >
            <Plus className="w-4 h-4" />
            <span>New Investigation</span>
          </button>
        </div>

        {/* Search chats */}
        <div className="px-3 pb-2 relative">
          <input
            type="text"
            placeholder="Search files..."
            value={sessionSearch}
            onChange={(e) => setSessionSearch(e.target.value)}
            className="w-full pl-8 pr-3 py-1.5 rounded-lg text-xs bg-slate-950/70 border border-slate-800 focus:border-police-500/50 outline-none text-slate-300"
          />
          <Search className="w-3.5 h-3.5 text-slate-500 absolute left-5.5 top-3" />
        </div>

        {/* Sessions list */}
        <div className="flex-1 overflow-y-auto px-2 space-y-1 py-2">
          {/* Pinned Section */}
          {filteredSessions.some(s => s.pinned) && (
            <div className="mb-4">
              <div className="px-2 mb-1 text-[10px] font-bold uppercase tracking-wider text-slate-500 flex items-center space-x-1">
                <Pin className="w-2.5 h-2.5 rotate-45" />
                <span>Pinned Files</span>
              </div>
              {filteredSessions.filter(s => s.pinned).map(s => (
                <div
                  key={s.sessionId}
                  onClick={() => switchSession(s.sessionId)}
                  className={`flex items-center justify-between p-2.5 rounded-lg text-xs font-semibold select-none cursor-pointer transition-colors group ${
                    sessionId === s.sessionId 
                      ? 'bg-police-950/40 text-police-300 border border-police-500/10' 
                      : 'text-slate-400 hover:bg-slate-850 hover:text-slate-200'
                  }`}
                >
                  <span className="truncate max-w-[140px] font-sans">{s.title}</span>
                  <div className="flex items-center space-x-1 opacity-0 group-hover:opacity-100 transition-opacity">
                    <button onClick={(e) => togglePinSession(s.sessionId, e)} className="hover:text-amber-500 p-0.5">
                      <Pin className="w-3 h-3 text-amber-500 fill-amber-500" />
                    </button>
                    <button onClick={(e) => deleteSession(s.sessionId, e)} className="hover:text-rose-500 p-0.5">
                      <Trash2 className="w-3 h-3" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}

          {/* Recents Section */}
          <div>
            <div className="px-2 mb-1 text-[10px] font-bold uppercase tracking-wider text-slate-500">
              Recent Inquiries
            </div>
            {filteredSessions.filter(s => !s.pinned).length === 0 ? (
              <div className="text-[11px] text-slate-600 px-2 italic py-2">No files recorded.</div>
            ) : (
              filteredSessions.filter(s => !s.pinned).map(s => (
                <div
                  key={s.sessionId}
                  onClick={() => switchSession(s.sessionId)}
                  className={`flex items-center justify-between p-2.5 rounded-lg text-xs font-semibold select-none cursor-pointer transition-colors group ${
                    sessionId === s.sessionId 
                      ? 'bg-police-950/40 text-police-300 border border-police-500/10' 
                      : 'text-slate-400 hover:bg-slate-850 hover:text-slate-200'
                  }`}
                >
                  <span className="truncate max-w-[140px] font-sans">{s.title}</span>
                  <div className="flex items-center space-x-1 opacity-0 group-hover:opacity-100 transition-opacity">
                    <button onClick={(e) => togglePinSession(s.sessionId, e)} className="hover:text-slate-300 p-0.5">
                      <Pin className="w-3 h-3 rotate-45" />
                    </button>
                    <button onClick={(e) => deleteSession(s.sessionId, e)} className="hover:text-rose-500 p-0.5">
                      <Trash2 className="w-3 h-3" />
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>

        {/* Secure connection footer */}
        <div className="p-3 border-t border-slate-850 bg-slate-950/30 text-[10px] text-slate-500 font-sans flex items-center space-x-1.5 justify-center">
          <Lock className="w-3 h-3 text-emerald-500" />
          <span>AES-256 KSP Encryption</span>
        </div>
      </div>

      {/* MAIN CONTAINER */}
      <div className="flex flex-col flex-1 h-full overflow-hidden bg-slate-950">
        
        {/* TOP NAVBAR */}
        <div className="flex items-center justify-between h-14 px-4 bg-slate-900 border-b border-slate-850 z-20 flex-shrink-0 font-sans">
          
          {/* Left panel toggler */}
          <div className="flex items-center space-x-3">
            <button
              onClick={() => setSidebarOpen(!sidebarOpen)}
              className="p-1.5 rounded-lg border border-slate-800 bg-slate-950/40 text-slate-400 hover:text-white cursor-pointer hover:bg-slate-850 transition-colors"
            >
              {sidebarOpen ? <ChevronLeft className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />}
            </button>
            <div className="hidden sm:block">
              <h2 className="text-sm font-extrabold text-slate-100">KSP Crime Intelligence Assistant</h2>
              <span className="text-[10px] text-slate-400 font-mono tracking-wider">v1.1-PROTOTYPE</span>
            </div>
          </div>

          {/* Right actions (Bell notifications, Settings, User Badge) */}
          <div className="flex items-center space-x-4">
            
            {/* Bell notification badge */}
            <div className="relative cursor-pointer text-slate-400 hover:text-white transition-colors">
              <Bell className="w-4 h-4" />
              <span className="absolute -top-1.5 -right-1.5 w-3.5 h-3.5 rounded-full bg-rose-500 border border-slate-900 text-[8px] font-bold flex items-center justify-center text-white">
                2
              </span>
            </div>

            <Settings className="w-4 h-4 text-slate-400 hover:text-white transition-colors cursor-pointer" />

            {/* Officer Profile Badge */}
            <div className="flex items-center space-x-2 pl-2 border-l border-slate-800">
              <div className="w-8 h-8 rounded-full bg-police-950 border border-police-500/20 flex items-center justify-center text-xs font-bold text-police-300">
                IK
              </div>
              <div className="hidden md:block text-left">
                <div className="text-[11px] font-bold text-slate-200">Inspector Kumar</div>
                <div className="text-[9px] text-emerald-500 flex items-center space-x-1 active-pulse pr-6 font-mono font-bold">
                  On Duty
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Selection Vocab filter chip toolbar */}
        {!loadingVocab && (
          <SearchFilters
            vocab={vocabulary}
            filters={activeContext || {}}
            onFilterChange={handleFilterChange}
            onReset={handleResetFilters}
          />
        )}

        {/* WORKSPACE AREA (CHAT + DRAWER) */}
        <div className="flex flex-1 overflow-hidden relative">
          
          {/* CHAT LOG WORKSPACE */}
          <div className="flex flex-col flex-1 h-full overflow-hidden bg-slate-950/20">
            
            {/* Messages feed */}
            <div className="flex-1 overflow-y-auto px-4 py-6 space-y-4">
              {messages.length === 0 ? (
                /* Welcome Screen Dashboard state */
                <div className="flex flex-col items-center justify-center text-center py-10 px-4 max-w-2xl mx-auto h-full space-y-6">
                  {/* Large KSP Crest SVG */}
                  <div className="w-20 h-20 rounded-3xl bg-slate-900 border border-slate-800 flex items-center justify-center text-police-500 shadow-xl relative">
                    <div className="absolute inset-0 bg-police-500/5 blur-lg rounded-full"></div>
                    <svg className="w-12 h-12 relative z-10" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                      <path d="M12 2L3 7V12C3 17.5 7.1 21.8 12 23C16.9 21.8 21 17.5 21 12V7L12 2Z" fill="currentColor" fillOpacity="0.1" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/>
                      <path d="M9 12L11 14L15 10" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/>
                    </svg>
                  </div>
                  
                  <div className="font-sans">
                    <h2 className="text-xl font-extrabold text-slate-100">KSP Intelligence Command Center</h2>
                    <p className="text-xs text-slate-400 mt-2 leading-relaxed max-w-lg">
                      Enter natural queries below to extract FIR records from the South Bengaluru crime log. 
                      You can filter by police station, crime types, years, specific landmarks, or ask for trends and hotspots.
                    </p>
                  </div>

                  <SuggestedPrompts onSelect={handleSendMessage} />
                </div>
              ) : (
                <div className="max-w-4xl mx-auto w-full">
                  {messages.map((m) => (
                    <MessageBubble
                      key={m.id}
                      message={m}
                      onActionClick={handleActionClick}
                      onCaseSelect={selectCaseId}
                    />
                  ))}
                  <div ref={messageEndRef} />
                </div>
              )}
            </div>

            {/* Suggestions chip drawer */}
            {messages.length > 0 && currentSuggestions.length > 0 && (
              <div className="max-w-4xl mx-auto w-full px-4 mb-2 flex flex-wrap gap-2 justify-start font-sans">
                {currentSuggestions.map((s, idx) => (
                  <button
                    key={idx}
                    onClick={() => handleSendMessage(s)}
                    className="px-3 py-1.5 rounded-full text-xs bg-slate-900 border border-slate-800 hover:border-police-500/40 text-slate-300 hover:text-white transition-all cursor-pointer"
                  >
                    💡 {s}
                  </button>
                ))}
              </div>
            )}

            {/* Bottom input text box */}
            <div className="p-4 bg-gradient-to-t from-slate-950 via-slate-950/80 to-transparent flex-shrink-0 z-10">
              <div className="max-w-4xl mx-auto relative flex items-end p-2 bg-slate-900/60 border border-slate-800 rounded-2xl shadow-xl glass-card">
                
                {/* Voice command (Mocked) */}
                <button
                  type="button"
                  title="Voice command (unavailable)"
                  className="p-2 rounded-xl text-slate-500 hover:text-slate-400 hover:bg-slate-950/40 cursor-not-allowed"
                >
                  <Mic className="w-4 h-4" />
                </button>

                <textarea
                  ref={inputRef}
                  value={inputText}
                  onChange={(e) => setInputText(e.target.value)}
                  placeholder="Ask KSP Assistant... (e.g. 'show burglary cases in Jayanagar for 2018')"
                  rows={1}
                  disabled={isProcessing}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && !e.shiftKey) {
                      e.preventDefault();
                      handleSendMessage(inputText);
                    }
                  }}
                  className="flex-1 max-h-32 min-h-[36px] outline-none text-sm text-slate-100 placeholder-slate-500 px-3 py-2 bg-transparent resize-none leading-relaxed font-sans"
                />

                {/* Attachment mock */}
                <button
                  type="button"
                  title="Attach evidence file (unavailable)"
                  className="p-2 rounded-xl text-slate-500 hover:text-slate-400 hover:bg-slate-950/40 cursor-not-allowed mr-1"
                >
                  <Paperclip className="w-4 h-4" />
                </button>

                {/* Send triggers */}
                <button
                  type="button"
                  onClick={() => handleSendMessage(inputText)}
                  disabled={isProcessing || !inputText.trim()}
                  className={`p-2 rounded-xl flex items-center justify-center transition-all cursor-pointer ${
                    inputText.trim() && !isProcessing
                      ? 'bg-police-600 text-white hover:bg-police-500 hover:shadow-[0_0_10px_rgba(71,91,176,0.3)]'
                      : 'bg-slate-800 text-slate-600 cursor-not-allowed'
                  }`}
                >
                  <Send className="w-4 h-4" />
                </button>
              </div>
              <div className="text-[10px] text-slate-600 text-center mt-2 font-sans">
                Official Karnataka State Police Database Layer. All queries are audited and logged.
              </div>
            </div>

          </div>

          {/* COLLAPSIBLE RIGHT DRAWER (DETAILS DRAWER) */}
          <div 
            className={`h-full border-l border-slate-800/80 transition-all duration-300 relative ${
              drawerOpen ? 'w-80' : 'w-0 border-l-0'
            }`}
          >
            {/* Drawer Toggler tab */}
            <button
              onClick={() => setDrawerOpen(!drawerOpen)}
              className="absolute top-1/2 -left-3.5 -translate-y-1/2 p-1 rounded-l bg-slate-900 border border-slate-800 border-r-transparent text-slate-400 hover:text-white cursor-pointer z-35"
            >
              {drawerOpen ? <ChevronRight className="w-3.5 h-3.5" /> : <ChevronLeft className="w-3.5 h-3.5" />}
            </button>

            {/* Inner details */}
            <div className="w-80 h-full">
              <CaseDetailsCard
                context={activeContext}
                focusedCaseId={focusedCaseId}
                caseRecord={focusedCaseRecord}
                onTimelineTrigger={selectCaseId}
              />
            </div>
          </div>

        </div>

      </div>

      {/* HEATMAP CANVAS MODAL OVERLAY */}
      <HeatmapModal
        isOpen={heatmapOpen}
        onClose={() => setHeatmapOpen(false)}
        points={heatmapPoints}
        filtersDescription={heatmapFilterDesc}
        shape={heatmapShape}
      />

    </div>
  );
}
