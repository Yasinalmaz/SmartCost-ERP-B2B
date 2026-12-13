// Web: tarayıcının Web Speech API'si (Chrome/Edge'de Türkçe konuşma tanıma ve sesli okuma).
import 'dart:js_interop';
import 'dart:js_interop_unsafe';

JSObject? _tanima;

JSFunction? get _tanimaKurucusu {
  if (globalContext.has('SpeechRecognition')) return globalContext['SpeechRecognition'] as JSFunction;
  if (globalContext.has('webkitSpeechRecognition')) return globalContext['webkitSpeechRecognition'] as JSFunction;
  return null;
}

bool get sesTanimaDestekli => _tanimaKurucusu != null;

bool get sesliOkumaDestekli => globalContext.has('speechSynthesis') && globalContext.has('SpeechSynthesisUtterance');

/// Mikrofonu açar; konuşma bitince tanınan metni [sonuc] ile verir, her durumda sonunda [bitti] çağrılır.
void dinlemeyeBasla({required void Function(String metin) sonuc, required void Function() bitti}) {
  final kurucu = _tanimaKurucusu;
  if (kurucu == null) {
    bitti();
    return;
  }
  dinlemeyiDurdur();
  final t = kurucu.callAsConstructor<JSObject>();
  t['lang'] = 'tr-TR'.toJS;
  t['interimResults'] = false.toJS;
  t['maxAlternatives'] = 1.toJS;

  void sonucGeldi(JSObject olay) {
    final sonuclar = olay['results'] as JSObject?;
    final ilk = sonuclar?['0'] as JSObject?;
    final alternatif = ilk?['0'] as JSObject?;
    final metin = (alternatif?['transcript'] as JSString?)?.toDart ?? '';
    if (metin.trim().isNotEmpty) sonuc(metin.trim());
  }

  void sonlandi() {
    _tanima = null;
    bitti();
  }

  void hataOldu(JSObject olay) {}

  t['onresult'] = sonucGeldi.toJS;
  t['onend'] = sonlandi.toJS;
  t['onerror'] = hataOldu.toJS;
  _tanima = t;
  t.callMethod<JSAny?>('start'.toJS);
}

void dinlemeyiDurdur() {
  _tanima?.callMethod<JSAny?>('stop'.toJS);
  _tanima = null;
}

/// Metni Türkçe sesle okur (önceki okumayı keser).
void sesliOku(String metin) {
  if (!sesliOkumaDestekli || metin.trim().isEmpty) return;
  final sentez = globalContext['speechSynthesis'] as JSObject;
  final kurucu = globalContext['SpeechSynthesisUtterance'] as JSFunction;
  final soz = kurucu.callAsConstructor<JSObject>(metin.toJS);
  soz['lang'] = 'tr-TR'.toJS;
  soz['rate'] = 1.05.toJS;
  sentez.callMethod<JSAny?>('cancel'.toJS);
  sentez.callMethod<JSAny?>('speak'.toJS, soz);
}

void okumayiDurdur() {
  if (!sesliOkumaDestekli) return;
  (globalContext['speechSynthesis'] as JSObject).callMethod<JSAny?>('cancel'.toJS);
}
