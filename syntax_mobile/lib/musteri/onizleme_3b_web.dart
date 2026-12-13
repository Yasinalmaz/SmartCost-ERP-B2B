// Web: backend'in sunduğu three.js 3B görüntüleyicisini (backend/web3d/onizleme.html) iframe olarak gömer.
import 'dart:js_interop';
import 'dart:js_interop_unsafe';

import 'package:flutter/widgets.dart';

Widget? webOnizleme(String adres) => HtmlElementView.fromTagName(
      key: ValueKey(adres),
      tagName: 'iframe',
      onElementCreated: (Object eleman) {
        final iframe = eleman as JSObject;
        iframe['src'] = adres.toJS;
        iframe['title'] = '3B önizleme'.toJS;
        final stil = iframe['style'] as JSObject;
        stil['border'] = '0'.toJS;
        stil['width'] = '100%'.toJS;
        stil['height'] = '100%'.toJS;
        stil['display'] = 'block'.toJS;
      },
    );
