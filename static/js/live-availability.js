(() => {
 const count = document.getElementById('availableCount');
 const note = document.getElementById('availabilityNote');
 if (!count || !note) return;
 async function refresh() {
   const controller = new AbortController();
   const timeout = setTimeout(() => controller.abort(), 5000);
   try {
     const response = await fetch('/api/slots', {cache:'no-store', signal:controller.signal});
     if (!response.ok) throw new Error('Unavailable');
     const data = await response.json();
     if (!Array.isArray(data.slots)) throw new Error('Invalid response');
     const available = data.slots.filter(s => s.status === 'Available').length;
     const unknown = data.slots.filter(s => !['Available','Occupied','Reserved'].includes(s.status)).length;
     count.textContent = String(available);
     note.textContent = unknown ? `${unknown} slot(s) awaiting sensor data` : 'Live · updated ' + new Date().toLocaleTimeString();
   } catch (_) { count.textContent = '—'; note.textContent = 'Live availability unavailable'; }
   finally { clearTimeout(timeout); setTimeout(refresh, 2000); }
 }
 refresh();
})();
