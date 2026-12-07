// The student form state, shared by index.html and profile.html; needs items.js.
function studentForm() {
  const sections = SECTIONS.map((section, si) => ({
    ...section,
    id: `s${si + 1}`,
    number: si + 1,
    items: section.items.map((raw, ii) => {
      const item = typeof raw === 'string' ? { label: raw } : { ...raw };
      item.key = `f${si + 1}_${ii + 1}`;
      item.kind = item.one ? 'one' : item.many ? 'many' : item.number ? 'number' : 'text';
      return item;
    }),
  }));
  const emptyValues = () => {
    const values = {};
    sections.forEach((s) => {
      s.items.forEach((it) => { values[it.key] = it.kind === 'many' ? [] : ''; });
      values[`${s.id}_notes`] = '';
    });
    return values;
  };

  return {
    sections,
    open: {},
    v: emptyValues(),
    status: '',

    init() {
      window.addEventListener('beforeunload', (event) => {
        if (this.anyFilled()) { event.preventDefault(); event.returnValue = ''; }
      });
    },
    mainText(it) {
      const value = this.v[it.key];
      return Array.isArray(value) ? value.join('، ') : String(value).trim();
    },
    notesText(s) { return this.v[`${s.id}_notes`].trim(); },
    allOpen() { return this.sections.every((s) => this.open[s.id]); },
    toggleAll() {
      const target = !this.allOpen();
      this.sections.forEach((s) => { this.open[s.id] = target; });
    },
    // Reads back a file made by download(): "N. title", then "- label: value" lines,
    // then "ملاحظات القسم:" followed by note lines that each start with ">".
    loadText(text) {
      const values = emptyValues();
      const notes = {};
      let section = null;
      let inNotes = false;
      let inPlan = false;
      let loaded = 0;
      let moved = 0;
      let dropped = 0;
      const addNote = (s, line) => { (notes[s.id] = notes[s.id] || []).push(line); };
      text.replace(/^﻿/, '').split(/\r?\n/).forEach((rawLine) => {
        const line = rawLine.trim();
        const heading = line.match(/^(\d+)\.\s/);
        if (heading) {
          section = this.sections[Number(heading[1]) - 1] || null;
          inNotes = false;
          return;
        }
        if (!section) {
          // profile.html writes its teaching plan here; it is rebuilt from the values.
          if (line === 'خطة التعليم:') inPlan = true;
          if (line && !inPlan && !/^(ملف الطالب|التاريخ):/.test(line)) dropped += 1;
          return;
        }
        if (line === 'ملاحظات القسم:') { inNotes = true; return; }
        if (inNotes && line.startsWith('>')) { addNote(section, line.slice(1).trim()); return; }
        const it = line.startsWith('- ')
          && section.items.find((item) => line.startsWith(`- ${item.label}: `));
        if (!it) {
          // A line hand-edited out of the expected shape goes to the section notes, not away.
          if (line) { addNote(section, line); moved += 1; }
          return;
        }
        const value = line.slice(it.label.length + 4).trim();
        loaded += 1;
        if (!it.one && !it.many) { values[it.key] = value; return; }
        const picked = value ? value.split(/،|؛/).map((x) => x.trim()).filter(Boolean) : [];
        const options = it.one || it.many;
        const known = picked.filter((x) => options.includes(x));
        const unknown = picked.filter((x) => !options.includes(x));
        values[it.key] = it.many ? known : (known[0] || '');
        // Words the lists do not know go to the section notes, so nothing in the file is lost.
        if (unknown.length) addNote(section, `${it.label}: ${unknown.join('، ')}`);
      });
      Object.entries(notes).forEach(([id, lines]) => {
        values[`${id}_notes`] = lines.join('\n').trim();
        loaded += 1;
      });
      return { values, loaded, moved, dropped };
    },
    pickFile() { this.$refs.file.click(); },
    async openFile(event) {
      const file = event.target.files[0];
      event.target.value = '';
      if (!file) return;
      let result;
      try {
        result = this.loadText(await file.text());
      } catch (error) {
        this.announce('تعذّرت قراءة الملف.');
        return;
      }
      if (!result.loaded) { this.announce('لم يُعرف في الملف بندٌ من بنود النموذج.'); return; }
      if (this.anyFilled() && !confirm('في النموذج بيانات؛ أتستبدل بها ما في الملف؟')) return;
      this.v = result.values;
      const notes = [`فُتح الملف؛ البنود المملوءة فيه: ${result.loaded}.`];
      if (result.moved) notes.push(`أسطر لم تُعرف فنُقلت إلى ملاحظات أقسامها: ${result.moved}.`);
      if (result.dropped) notes.push(`أسطر خارج الأقسام لم تُقرأ: ${result.dropped}.`);
      this.announce(notes.join(' '));
    },
    isFilled(it) { return this.mainText(it) !== ''; },
    filledCount(s) { return s.items.filter((it) => this.isFilled(it)).length; },
    hasData(s) { return this.filledCount(s) > 0 || this.notesText(s) !== ''; },
    anyFilled() { return this.sections.some((s) => this.hasData(s)); },
    studentName() { return this.v.f1_1.trim(); },
    announce(message) {
      // Clear first so the same message is announced again by screen readers.
      this.status = '';
      setTimeout(() => { this.status = message; }, 50);
    },
    buildText() {
      const lines = [`ملف الطالب: ${this.studentName() || 'بلا اسم'}`,
        `التاريخ: ${new Date().toISOString().slice(0, 10)}`];
      this.sections.forEach((s) => {
        if (!this.hasData(s)) return;
        lines.push('', `${s.number}. ${s.title}`);
        s.items.filter((it) => this.isFilled(it))
          .forEach((it) => lines.push(`- ${it.label}: ${this.mainText(it)}`));
        if (this.notesText(s)) {
          lines.push('ملاحظات القسم:');
          this.notesText(s).split(/\r?\n/).forEach((note) => lines.push(`> ${note.trim()}`));
        }
      });
      return `${lines.join('\r\n')}\r\n`;
    },
    fileName() {
      const name = this.studentName().replace(/[\\/:*?"<>|\u0000-\u001f]/g, '').replace(/\s+/g, ' ');
      return `ملف الطالب - ${name || 'بلا اسم'}.txt`;
    },
    download() {
      if (!this.anyFilled()) { this.announce('النموذج فارغ، فلا شيء يُنزَّل.'); return; }
      // The BOM lets Notepad and Word open the Arabic text correctly.
      const blob = new Blob(['﻿', this.buildText()], { type: 'text/plain;charset=utf-8' });
      const link = document.createElement('a');
      link.href = URL.createObjectURL(blob);
      link.download = this.fileName();
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
      this.announce(`نُزِّل الملف: ${this.fileName()}`);
    },
    async copy() {
      if (!this.anyFilled()) { this.announce('النموذج فارغ، فلا شيء يُنسخ.'); return; }
      try {
        await navigator.clipboard.writeText(this.buildText());
        this.announce('نُسخ نص الملف.');
      } catch (error) {
        this.announce('تعذّر النسخ في هذا المتصفح؛ نزّل الملف بدلاً منه.');
      }
    },
    clearAll() {
      if (!this.anyFilled()) { this.announce('النموذج فارغ أصلاً.'); return; }
      if (!confirm('أتفرغ النموذج كله؟ لا يمكن استرجاع ما كُتب.')) return;
      this.v = emptyValues();
      this.open = {};
      this.announce('فُرِّغ النموذج.');
      this.$refs.title.focus();
    },
  };
}
