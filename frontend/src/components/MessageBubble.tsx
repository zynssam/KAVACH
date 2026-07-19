import React, { useState } from 'react';
import { 
  User, 
  Bot, 
  Copy, 
  Check, 
  ThumbsUp, 
  ThumbsDown, 
  FileText, 
  Map, 
  TableProperties, 
  Download, 
  Timeline, 
  Clock, 
  RefreshCw 
} from 'lucide-react';
import { Message, CaseRecord } from '../types';
import { ShowOnMapButton } from '../features/map-intelligence';

interface MessageBubbleProps {
  message: Message;
  onActionClick: (action: string, caseId?: string) => void;
  onCaseSelect: (caseId: string) => void;
}

export const MessageBubble: React.FC<MessageBubbleProps> = ({ 
  message, 
  onActionClick,
  onCaseSelect 
}) => {
  const { sender, text, timestamp, suggestions, lastResults, isStreaming, statusUpdates } = message;
  const isAssistant = sender === 'assistant';

  const [copied, setCopied] = useState(false);
  const [feedback, setFeedback] = useState<'up' | 'down' | null>(null);

  const handleCopy = () => {
    navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  // Helper to parse text for case ID regex (KSP/SB/YYYY/Index) and make them clickable badges
  const renderFormattedText = (rawText: string) => {
    const caseIdRegex = /(KSP\/SB\/\d{4,9}\/\d{3,7})/g;
    const parts = rawText.split(caseIdRegex);

    return parts.map((part, index) => {
      if (caseIdRegex.test(part)) {
        return (
          <button
            key={index}
            onClick={() => onCaseSelect(part)}
            className="px-1.5 py-0.5 mx-0.5 rounded text-[11px] font-bold font-mono bg-police-900 text-police-300 border border-police-500/20 hover:border-police-500 hover:text-white transition-all cursor-pointer inline-block"
          >
            {part}
          </button>
        );
      }
      return part;
    });
  };

  // Helper to parse Markdown tables inside text
  const parseMarkdownTables = (inputText: string): React.ReactNode => {
    const lines = inputText.split('\n');
    const renderedElements: React.ReactNode[] = [];
    let inTable = false;
    let tableHeaders: string[] = [];
    let tableRows: string[][] = [];

    for (let i = 0; i < lines.length; i++) {
      const line = lines[i].trim();
      
      if (line.startsWith('|') && line.endsWith('|')) {
        // Table line
        if (!inTable) {
          inTable = true;
          // Extract headers
          tableHeaders = line.split('|').map(h => h.trim()).filter(h => h !== '');
          tableRows = [];
          // Skip divider row if next line is a divider
          if (i + 1 < lines.length && lines[i + 1].includes('-|-') || lines[i + 1].includes('---')) {
            i++; 
          }
        } else {
          // Regular row
          const cols = line.split('|').map(c => c.trim()).filter((_, idx, arr) => idx > 0 && idx < arr.length - 1);
          if (cols.length > 0) {
            tableRows.push(cols);
          }
        }
      } else {
        if (inTable) {
          // Render the table before continuing
          renderedElements.push(
            <div key={`table-${i}`} className="overflow-x-auto my-3 rounded-lg border border-slate-800">
              <table className="prose-table">
                <thead>
                  <tr>
                    {tableHeaders.map((h, idx) => (
                      <th key={idx}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {tableRows.map((row, rowIdx) => (
                    <tr key={rowIdx}>
                      {row.map((cell, cellIdx) => (
                        <td key={cellIdx}>{renderFormattedText(cell)}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          );
          inTable = false;
        }

        if (line) {
          // Check for bullet lists
          if (line.startsWith('-') || line.startsWith('*')) {
            renderedElements.push(
              <li key={i} className="ml-4 list-disc text-slate-300 leading-relaxed py-0.5 text-sm">
                {renderFormattedText(line.substring(1).trim())}
              </li>
            );
          } else {
            renderedElements.push(
              <p key={i} className="leading-relaxed text-slate-300 py-1 text-sm whitespace-pre-line">
                {renderFormattedText(line)}
              </p>
            );
          }
        } else {
          renderedElements.push(<div key={i} className="h-2" />);
        }
      }
    }

    // Flush table if end of text reached
    if (inTable) {
      renderedElements.push(
        <div key="table-flush" className="overflow-x-auto my-3 rounded-lg border border-slate-800">
          <table className="prose-table">
            <thead>
              <tr>
                {tableHeaders.map((h, idx) => (
                  <th key={idx}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {tableRows.map((row, rowIdx) => (
                <tr key={rowIdx}>
                  {row.map((cell, cellIdx) => (
                    <td key={cellIdx}>{renderFormattedText(cell)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
    }

    return <div>{renderedElements}</div>;
  };

  // Helper to segment response text into stylized cards (Summary, Key Findings, etc.)
  const renderStructuredContent = (rawText: string) => {
    // If text does not match standard chatbot sections, render simple markdown
    if (!rawText.includes('Summary') && !rawText.includes('Key Findings')) {
      return parseMarkdownTables(rawText);
    }

    const sections: { title: string; content: string }[] = [];
    const sectionHeaders = ['Summary', 'Key Findings', 'Important Details', 'Suggested Next Actions'];
    
    let currentHeader = '';
    let currentContent: string[] = [];

    const lines = rawText.split('\n');
    lines.forEach(line => {
      const trimmed = line.trim();
      if (sectionHeaders.includes(trimmed)) {
        if (currentHeader) {
          sections.push({ title: currentHeader, content: currentContent.join('\n') });
        }
        currentHeader = trimmed;
        currentContent = [];
      } else {
        currentContent.push(line);
      }
    });
    
    if (currentHeader) {
      sections.push({ title: currentHeader, content: currentContent.join('\n') });
    }

    return (
      <div className="space-y-4">
        {sections.map((sec, index) => {
          let cardStyle = "border-slate-800/60 bg-slate-950/20";
          let badgeStyle = "text-slate-400 bg-slate-800/40";
          
          if (sec.title === 'Summary') {
            cardStyle = "border-police-500/20 bg-police-950/5";
            badgeStyle = "text-police-400 bg-police-950/50 border border-police-500/10";
          } else if (sec.title === 'Important Details') {
            cardStyle = "border-amber-500/20 bg-amber-950/5";
            badgeStyle = "text-amber-400 bg-amber-950/30 border border-amber-500/10";
          }

          // Skip rendering Suggested Next Actions text block if we are rendering interactive buttons below
          if (sec.title === 'Suggested Next Actions') {
            return null;
          }

          return (
            <div key={index} className={`p-4 rounded-xl border ${cardStyle} transition-all duration-350`}>
              <div className="flex items-center justify-between mb-2">
                <span className={`px-2 py-0.5 rounded text-[10px] uppercase font-bold tracking-wider font-sans ${badgeStyle}`}>
                  {sec.title}
                </span>
              </div>
              <div className="text-slate-300 font-sans text-sm">
                {parseMarkdownTables(sec.content)}
              </div>
            </div>
          );
        })}
      </div>
    );
  };

  // Determine active Case ID from memory results or formatted responses
  const getActiveCaseId = (): string | undefined => {
    if (message.lastFocusedCaseId) return message.lastFocusedCaseId;
    if (lastResults && lastResults.length === 1) return lastResults[0].Case_ID;
    
    // Scan text for Case ID
    const match = text.match(/(KSP\/SB\/\d{4,9}\/\d{3,7})/);
    return match ? match[0] : undefined;
  };

  const activeCaseId = getActiveCaseId();

  return (
    <div className={`flex w-full mb-6 ${sender === 'officer' ? 'justify-end' : 'justify-start'}`}>
      <div className={`flex items-start max-w-[85%] sm:max-w-[80%] space-x-3`}>
        {/* Avatar Left */}
        {!isAssistant && (
          <div className="w-8 h-8 rounded-lg bg-slate-900 border border-slate-800 flex items-center justify-center flex-shrink-0 text-slate-400 order-2 ml-3">
            <User className="w-4 h-4" />
          </div>
        )}
        {isAssistant && (
          <div className="w-8 h-8 rounded-lg bg-police-950 border border-police-500/20 flex items-center justify-center flex-shrink-0 text-police-400">
            <Bot className="w-4 h-4" />
          </div>
        )}

        {/* Message Card */}
        <div className={`flex flex-col ${sender === 'officer' ? 'items-end' : 'items-start'}`}>
          {/* Status logs (streaming phases) */}
          {isAssistant && statusUpdates && statusUpdates.length > 0 && isStreaming && (
            <div className="mb-2 space-y-1.5 font-sans">
              {statusUpdates.map((statusText, idx) => {
                const isCompleted = idx < statusUpdates.length - 1 || !isStreaming;
                return (
                  <div key={idx} className="flex items-center space-x-2 text-xs">
                    {isCompleted ? (
                      <span className="text-emerald-500 font-bold">✓</span>
                    ) : (
                      <span className="w-3 h-3 border-2 border-police-500 border-t-transparent rounded-full animate-spin"></span>
                    )}
                    <span className={isCompleted ? "text-slate-400 font-medium" : "text-police-400 font-semibold animate-pulse"}>
                      {statusText}
                    </span>
                  </div>
                );
              })}
            </div>
          )}

          {/* Core Bubble Content */}
          <div 
            className={`px-4 py-3.5 rounded-2xl ${
              sender === 'officer' 
                ? 'bg-police-950/80 border border-police-500/30 text-slate-100 rounded-tr-none' 
                : 'bg-slate-900/60 border border-slate-800/80 text-slate-100 rounded-tl-none shadow-lg'
            }`}
          >
            {/* Loading/Streaming indicator for message text */}
            {isStreaming && text.length === 0 ? (
              <div className="flex items-center space-x-1.5 py-1 px-2">
                <span className="w-2 h-2 rounded-full bg-slate-400 typing-dot"></span>
                <span className="w-2 h-2 rounded-full bg-slate-400 typing-dot"></span>
                <span className="w-2 h-2 rounded-full bg-slate-400 typing-dot"></span>
              </div>
            ) : isAssistant ? (
              renderStructuredContent(text)
            ) : (
              <p className="leading-relaxed font-sans text-sm">{text}</p>
            )}
          </div>

          {/* Quick Action Button Chips on Response */}
          {isAssistant && !isStreaming && text.length > 0 && (
            <div className="flex flex-wrap gap-2 mt-3 justify-start max-w-full">
              {activeCaseId && (
                <>
                  <button
                    onClick={() => onActionClick('View FIR', activeCaseId)}
                    className="flex items-center space-x-1 px-3 py-1.5 rounded-lg border border-slate-800 bg-slate-950/40 hover:bg-slate-900 hover:border-police-500/40 text-xs text-slate-300 font-sans cursor-pointer transition-all duration-200"
                  >
                    <FileText className="w-3.5 h-3.5 text-police-400" />
                    <span>View FIR</span>
                  </button>
                  <button
                    onClick={() => onActionClick('Generate Summary', activeCaseId)}
                    className="flex items-center space-x-1 px-3 py-1.5 rounded-lg border border-slate-800 bg-slate-950/40 hover:bg-slate-900 hover:border-police-500/40 text-xs text-slate-300 font-sans cursor-pointer transition-all duration-200"
                  >
                    <RefreshCw className="w-3.5 h-3.5 text-purple-400" />
                    <span>Summary</span>
                  </button>
                  <button
                    onClick={() => onActionClick('Download PDF', activeCaseId)}
                    className="flex items-center space-x-1 px-3 py-1.5 rounded-lg border border-slate-800 bg-slate-950/40 hover:bg-slate-900 hover:border-police-500/40 text-xs text-slate-300 font-sans cursor-pointer transition-all duration-200"
                  >
                    <Download className="w-3.5 h-3.5 text-amber-500" />
                    <span>PDF</span>
                  </button>
                  <button
                    onClick={() => onActionClick('Export Excel', activeCaseId)}
                    className="flex items-center space-x-1 px-3 py-1.5 rounded-lg border border-slate-800 bg-slate-950/40 hover:bg-slate-900 hover:border-police-500/40 text-xs text-slate-300 font-sans cursor-pointer transition-all duration-200"
                  >
                    <TableProperties className="w-3.5 h-3.5 text-emerald-500" />
                    <span>Excel</span>
                  </button>
                  <button
                    onClick={() => onActionClick('View Timeline', activeCaseId)}
                    className="flex items-center space-x-1 px-3 py-1.5 rounded-lg border border-slate-800 bg-slate-950/40 hover:bg-slate-900 hover:border-police-500/40 text-xs text-slate-300 font-sans cursor-pointer transition-all duration-200"
                  >
                    <Clock className="w-3.5 h-3.5 text-cyan-400" />
                    <span>Timeline</span>
                  </button>
                </>
              )}

              {/* General Hotspot triggers */}
              {(text.includes('Hotspot') || text.includes('hotspot') || text.includes('Station') || text.includes('station')) && (
                <button
                  onClick={() => onActionClick('Show Heatmap')}
                  className="flex items-center space-x-1 px-3 py-1.5 rounded-lg border border-slate-800 bg-slate-950/40 hover:bg-slate-900 hover:border-police-500/40 text-xs text-slate-300 font-sans cursor-pointer transition-all duration-200"
                >
                  <Map className="w-3.5 h-3.5 text-rose-500" />
                  <span>Show Heatmap</span>
                </button>
              )}

              {activeCaseId && (
                <button
                  onClick={() => onActionClick('Find Similar Cases', activeCaseId)}
                  className="flex items-center space-x-1 px-3 py-1.5 rounded-lg border border-slate-800 bg-slate-950/40 hover:bg-slate-900 hover:border-police-500/40 text-xs text-slate-300 font-sans cursor-pointer transition-all duration-200"
                >
                  <RefreshCw className="w-3.5 h-3.5 text-teal-400" />
                  <span>Find Similar Cases</span>
                </button>
              )}

              {/* Maps & Location Intelligence Integration */}
              {message.map_available && message.map_points && message.map_points.length > 0 && (
                <ShowOnMapButton mapPoints={message.map_points} />
              )}
            </div>
          )}

          {/* Interactive follow-up suggestion chips */}
          {isAssistant && !isStreaming && suggestions && suggestions.length > 0 && (
            <div className="flex flex-wrap gap-2 mt-2.5 justify-start">
              {suggestions.map((sugg, idx) => (
                <button
                  key={idx}
                  onClick={() => onActionClick('Suggestion', sugg)}
                  className="px-2.5 py-1 rounded-full text-[11px] font-sans border border-slate-800 hover:border-police-500/40 bg-slate-900 hover:bg-slate-900 text-police-300 hover:text-white cursor-pointer transition-colors duration-200"
                >
                  ✨ {sugg}
                </button>
              ))}
            </div>
          )}

          {/* Footer Metadata (Timestamp, Copy Button, Likes Feedback) */}
          {!isStreaming && text.length > 0 && (
            <div className="flex items-center space-x-3 mt-1.5 text-[10px] text-slate-500 font-sans">
              <span>{timestamp}</span>
              {isAssistant && (
                <>
                  <button 
                    onClick={handleCopy} 
                    className="hover:text-slate-300 cursor-pointer flex items-center space-x-0.5 transition-colors"
                  >
                    {copied ? <Check className="w-3 h-3 text-emerald-500" /> : <Copy className="w-3 h-3" />}
                    <span>{copied ? 'Copied' : 'Copy'}</span>
                  </button>
                  <div className="w-px h-2.5 bg-slate-850" />
                  <button 
                    onClick={() => setFeedback(feedback === 'up' ? null : 'up')}
                    className={`hover:text-emerald-500 cursor-pointer transition-colors ${feedback === 'up' ? 'text-emerald-500' : ''}`}
                  >
                    <ThumbsUp className="w-3 h-3" />
                  </button>
                  <button 
                    onClick={() => setFeedback(feedback === 'down' ? null : 'down')}
                    className={`hover:text-rose-500 cursor-pointer transition-colors ${feedback === 'down' ? 'text-rose-500' : ''}`}
                  >
                    <ThumbsDown className="w-3 h-3" />
                  </button>
                </>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
