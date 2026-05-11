import { useEffect, useMemo, useRef, useState } from "react";
import { sendChatMessage, startColdCall } from "./api";

const initialLead = {
  name: "",
  phone: "",
  company: "",
  context: ""
};

export default function App() {
  const [message, setMessage] = useState("");
  const [messages, setMessages] = useState([
    { role: "assistant", content: "Ahoj, jsem AI asistent pro cold-calling a chat." }
  ]);
  const [isChatLoading, setIsChatLoading] = useState(false);
  const [lead, setLead] = useState(initialLead);
  const [campaignGoal, setCampaignGoal] = useState("Book a sales meeting");
  const [callResult, setCallResult] = useState("");
  const [isCallLoading, setIsCallLoading] = useState(false);

  const [liveGoal, setLiveGoal] = useState("Domluvit kratkou schuzku");
  const [customerLine, setCustomerLine] = useState("");
  const [liveReply, setLiveReply] = useState("");
  const [isLiveLoading, setIsLiveLoading] = useState(false);
  const [liveHistory, setLiveHistory] = useState([]);

  const [isAutoMode, setIsAutoMode] = useState(false);
  const [isListening, setIsListening] = useState(false);
  const [liveStatus, setLiveStatus] = useState("Auto mode vypnuty.");

  const recognitionRef = useRef(null);
  const autoModeRef = useRef(false);

  const historyForApi = useMemo(
    () => messages.filter((m) => m.role === "assistant" || m.role === "user"),
    [messages]
  );

  useEffect(() => {
    autoModeRef.current = isAutoMode;
  }, [isAutoMode]);

  useEffect(() => {
    return () => {
      window.speechSynthesis?.cancel();
      try {
        recognitionRef.current?.stop();
      } catch {
        // Ignore stopping errors during unmount.
      }
    };
  }, []);

  async function handleSend(e) {
    e.preventDefault();
    if (!message.trim() || isChatLoading) {
      return;
    }

    const outgoing = { role: "user", content: message.trim() };
    setMessages((prev) => [...prev, outgoing]);
    setMessage("");
    setIsChatLoading(true);

    try {
      const data = await sendChatMessage(outgoing.content, historyForApi);
      setMessages((prev) => [...prev, { role: "assistant", content: data.answer }]);
    } catch (error) {
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: `Chyba: ${error.message}` }
      ]);
    } finally {
      setIsChatLoading(false);
    }
  }

  function updateLead(field, value) {
    setLead((prev) => ({ ...prev, [field]: value }));
  }

  async function handleColdCall(e) {
    e.preventDefault();
    if (!lead.name || !lead.phone || isCallLoading) {
      setCallResult("Vypln jmeno a telefon.");
      return;
    }

    setIsCallLoading(true);
    setCallResult("");

    try {
      const data = await startColdCall({ lead, campaign_goal: campaignGoal });
      setCallResult(`Status: ${data.status}, Session: ${data.session_id}, Detail: ${data.detail}`);
      setLead(initialLead);
    } catch (error) {
      setCallResult(`Chyba: ${error.message}`);
    } finally {
      setIsCallLoading(false);
    }
  }

  function buildLivePrompt(userLine) {
    return [
      "Jsi muj AI asistent pro zivy telefonat v cestine.",
      "Napis jednu kratkou vetu, kterou mam TED rict.",
      "Bez odrazek, bez vysvetlovani, maximalne 20 slov.",
      `Cil hovoru: ${liveGoal}.`,
      `Klient rekl: ${userLine}`
    ].join(" ");
  }

  function speakReply(text) {
    return new Promise((resolve) => {
      if (!text.trim()) {
        resolve(false);
        return;
      }

      if (!("speechSynthesis" in window)) {
        setLiveReply("Tento prohlizec nepodporuje hlasovy vystup (SpeechSynthesis).");
        resolve(false);
        return;
      }

      window.speechSynthesis.cancel();
      const utterance = new SpeechSynthesisUtterance(text);
      utterance.lang = "cs-CZ";
      utterance.rate = 1;
      utterance.pitch = 1;
      utterance.onend = () => resolve(true);
      utterance.onerror = () => resolve(false);
      window.speechSynthesis.speak(utterance);
    });
  }

  async function generateLiveReplyFromLine(userLine, shouldSpeak) {
    setIsLiveLoading(true);
    const prompt = buildLivePrompt(userLine);

    try {
      const data = await sendChatMessage(prompt, liveHistory);
      const answer = (data.answer || "").trim();
      setLiveReply(answer);
      setLiveHistory((prev) => [
        ...prev,
        { role: "user", content: prompt },
        { role: "assistant", content: answer }
      ]);

      if (shouldSpeak) {
        await speakReply(answer);
      }
    } catch (error) {
      setLiveReply(`Chyba: ${error.message}`);
    } finally {
      setIsLiveLoading(false);
    }
  }

  function getRecognitionConstructor() {
    return window.SpeechRecognition || window.webkitSpeechRecognition;
  }

  function stopAutoMode() {
    autoModeRef.current = false;
    setIsAutoMode(false);
    setIsListening(false);
    setLiveStatus("Auto mode vypnuty.");
    window.speechSynthesis?.cancel();
    try {
      recognitionRef.current?.stop();
    } catch {
      // Ignore stop race conditions.
    }
  }

  function ensureRecognition() {
    if (recognitionRef.current) {
      return recognitionRef.current;
    }

    const Recognition = getRecognitionConstructor();
    if (!Recognition) {
      return null;
    }

    const recognition = new Recognition();
    recognition.lang = "cs-CZ";
    recognition.continuous = false;
    recognition.interimResults = false;

    recognition.onstart = () => {
      setIsListening(true);
      setLiveStatus("Posloucham klienta...");
    };

    recognition.onend = () => {
      setIsListening(false);
    };

    recognition.onerror = (event) => {
      setLiveStatus(`Chyba mikrofonu: ${event.error}`);
      if (event.error === "not-allowed" || event.error === "service-not-allowed") {
        stopAutoMode();
      }
    };

    recognition.onresult = async (event) => {
      const transcript = event.results?.[0]?.[0]?.transcript?.trim() || "";
      if (!transcript) {
        if (autoModeRef.current) {
          startListening();
        }
        return;
      }

      setCustomerLine(transcript);
      setLiveStatus(`Klient: ${transcript}`);
      await generateLiveReplyFromLine(transcript, true);

      if (autoModeRef.current) {
        startListening();
      }
    };

    recognitionRef.current = recognition;
    return recognition;
  }

  function startListening() {
    if (!autoModeRef.current) {
      return;
    }

    const recognition = ensureRecognition();
    if (!recognition || isLiveLoading) {
      return;
    }

    try {
      recognition.start();
    } catch {
      setTimeout(() => {
        if (autoModeRef.current) {
          startListening();
        }
      }, 300);
    }
  }

  function startAutoMode() {
    const Recognition = getRecognitionConstructor();
    if (!Recognition) {
      setLiveStatus("Tento prohlizec nepodporuje SpeechRecognition (zkus Chrome/Edge).");
      return;
    }

    autoModeRef.current = true;
    setIsAutoMode(true);
    setLiveStatus("Spoustim auto mode...");
    startListening();
  }

  async function handleLiveReply(e) {
    e.preventDefault();
    if (!customerLine.trim() || isLiveLoading) {
      return;
    }

    const userLine = customerLine.trim();
    setCustomerLine("");
    await generateLiveReplyFromLine(userLine, true);
  }

  return (
    <div className="page">
      <header className="hero">
        <h1>Octopus AI Caller</h1>
        <p>AI mluvi za tebe: jednoduche manualni volani s hlasem</p>
      </header>

      <main className="layout">
        <section className="panel">
          <h2>AI Mluvi Za Tebe (Simple Mode)</h2>
          <form onSubmit={handleLiveReply} className="stack">
            <input
              value={liveGoal}
              onChange={(e) => setLiveGoal(e.target.value)}
              placeholder="Cil hovoru"
            />
            <textarea
              value={customerLine}
              onChange={(e) => setCustomerLine(e.target.value)}
              placeholder="Co prave rekl klient?"
              rows={3}
            />
            <button type="submit" disabled={isLiveLoading}>
              {isLiveLoading ? "Generuji repliku..." : "Navrhni co mam rict"}
            </button>
          </form>

          <div className="inline-actions">
            <button type="button" onClick={startAutoMode} disabled={isAutoMode}>
              Zapnout auto odpovidani
            </button>
            <button type="button" onClick={stopAutoMode} disabled={!isAutoMode}>
              Vypnout auto odpovidani
            </button>
          </div>

          <p className="status-line">
            Stav: {liveStatus} {isListening ? "(mikrofon aktivni)" : ""}
          </p>

          <div className="result">
            <strong>AI replika:</strong> {liveReply || "(zatim prazdne)"}
          </div>

          <div className="inline-actions">
            <button type="button" onClick={() => void speakReply(liveReply)}>
              Prehrat znovu hlasem
            </button>
            <button type="button" onClick={() => window.speechSynthesis?.cancel()}>
              Zastavit hlas
            </button>
          </div>
        </section>

        <section className="panel">
          <h2>AI Chatbot</h2>
          <div className="chat-box">
            {messages.map((m, i) => (
              <div key={i} className={`bubble ${m.role}`}>
                <strong>{m.role === "user" ? "Ty" : "AI"}:</strong> {m.content}
              </div>
            ))}
          </div>
          <form onSubmit={handleSend} className="stack">
            <textarea
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              placeholder="Napis zpravu..."
              rows={3}
            />
            <button type="submit" disabled={isChatLoading}>
              {isChatLoading ? "Odesilam..." : "Poslat"}
            </button>
          </form>
        </section>

        <section className="panel">
          <h2>AI Cold Caller</h2>
          <form onSubmit={handleColdCall} className="stack">
            <input
              value={lead.name}
              onChange={(e) => updateLead("name", e.target.value)}
              placeholder="Jmeno leadu"
            />
            <input
              value={lead.phone}
              onChange={(e) => updateLead("phone", e.target.value)}
              placeholder="Telefon (+420...)"
            />
            <input
              value={lead.company}
              onChange={(e) => updateLead("company", e.target.value)}
              placeholder="Firma"
            />
            <textarea
              value={lead.context}
              onChange={(e) => updateLead("context", e.target.value)}
              placeholder="Kontext (bolest, potreba, segment...)"
              rows={3}
            />
            <input
              value={campaignGoal}
              onChange={(e) => setCampaignGoal(e.target.value)}
              placeholder="Cil kampane"
            />
            <button type="submit" disabled={isCallLoading}>
              {isCallLoading ? "Planuji hovor..." : "Spustit cold call"}
            </button>
          </form>
          <p className="result">{callResult}</p>
        </section>
      </main>
    </div>
  );
}
