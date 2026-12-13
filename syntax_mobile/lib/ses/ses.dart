/// Tarayıcının konuşma tanıma (mikrofon → metin) ve sesli okuma (metin → ses) özellikleri.
/// Web'de Web Speech API kullanılır; diğer platformlarda özellikler kapalıdır.
library;

export 'ses_stub.dart' if (dart.library.js_interop) 'ses_web.dart';
