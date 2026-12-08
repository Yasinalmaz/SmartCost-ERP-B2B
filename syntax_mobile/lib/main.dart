import 'package:flutter/material.dart';

import 'api.dart';
import 'giris_sayfasi.dart';
import 'musteri/musteri_portali.dart';
import 'tema.dart';
import 'yonetici/yonetici_giris_sayfasi.dart';
import 'yonetici/yonetici_paneli.dart';

void main() => runApp(const SmartCostUygulamasi());

/// Giriş adresleri birbirinden ayrıdır:
///   Müşteri portalı : http://localhost:5000/
///   Yönetim paneli  : http://localhost:5000/#/yonetim
const String yonetimYolu = '/yonetim';

class SmartCostUygulamasi extends StatelessWidget {
  const SmartCostUygulamasi({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'SmartCost B2B',
      debugShowCheckedModeBanner: false,
      theme: uygulamaTemasi(),
      // initialRoute verilmez: Flutter Web başlangıç rotasını adres çubuğundan (#/yonetim) alır.
      onGenerateInitialRoutes: (ilkRota) => [_rota(ilkRota)],
      onGenerateRoute: (ayar) => _rota(ayar.name ?? '/'),
    );
  }
}

Route<void> _rota(String ad) {
  final yonetim = ad == yonetimYolu || ad.startsWith('$yonetimYolu/');
  return MaterialPageRoute<void>(
    settings: RouteSettings(name: yonetim ? yonetimYolu : '/'),
    builder: (_) => _OturumKapisi(yonetim: yonetim),
  );
}

/// Oturum yoksa adrese göre müşteri ya da yönetici giriş sayfasını, oturum varsa rolüne uygun ekranı gösterir.
class _OturumKapisi extends StatelessWidget {
  const _OturumKapisi({required this.yonetim});
  final bool yonetim;

  @override
  Widget build(BuildContext context) {
    return ValueListenableBuilder<Kullanici?>(
      valueListenable: Api.oturum,
      builder: (context, kullanici, _) {
        if (kullanici == null) {
          return Title(
            title: yonetim ? 'SmartCost · Yönetim Paneli Girişi' : 'SmartCost B2B · Müşteri Girişi',
            color: lacivert,
            child: yonetim ? const YoneticiGirisSayfasi() : const GirisSayfasi(),
          );
        }
        return kullanici.yonetici ? const YoneticiPaneli() : const MusteriPortali();
      },
    );
  }
}
