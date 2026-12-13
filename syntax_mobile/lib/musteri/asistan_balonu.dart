import 'dart:async';
import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../tema.dart';
import 'asistan_sayfasi.dart';

/// Web sitelerindeki canlı destek gibi sağ altta duran satış asistanı düğmesi ve açılır sohbet penceresi.
/// Sayfanın üstünde [Positioned.fill] içinde kullanılır; boş alanlar tıklamayı alttaki sayfaya geçirir.
class AsistanBalonu extends StatefulWidget {
  const AsistanBalonu({super.key, required this.siparislerimeGit});
  final VoidCallback siparislerimeGit;

  @override
  State<AsistanBalonu> createState() => _AsistanBalonuState();
}

class _AsistanBalonuState extends State<AsistanBalonu> with SingleTickerProviderStateMixin {
  late final AnimationController _nabiz =
      AnimationController(vsync: this, duration: const Duration(milliseconds: 1600))..repeat();
  bool _acik = false;
  bool _olusturuldu = false; // sohbet ilk açılışta kurulur, sonra kapansa da durumu korunur
  bool _tanitim = false;
  bool _okunmamis = true;
  bool _tamEkran = false;
  Timer? _zamanlayici;

  @override
  void initState() {
    super.initState();
    _zamanlayici = Timer(const Duration(milliseconds: 1500), () {
      if (mounted && !_acik) setState(() => _tanitim = true);
    });
  }

  @override
  void dispose() {
    _zamanlayici?.cancel();
    _nabiz.dispose();
    super.dispose();
  }

  void _ac() => setState(() {
        _acik = true;
        _olusturuldu = true;
        _tanitim = false;
        _okunmamis = false;
      });

  void _kapat() => setState(() {
        _acik = false;
        _tamEkran = false;
      });

  @override
  Widget build(BuildContext context) {
    final ekran = MediaQuery.sizeOf(context);
    final mobil = ekran.width < 600;
    final kenar = mobil ? 16.0 : 24.0;
    final pencereYuksekligi = math.min(700.0, ekran.height - 120);

    return Stack(children: [
      // ------------------------------------------------ sohbet penceresi
      if (_olusturuldu)
        Positioned(
          right: mobil || _tamEkran ? 0 : kenar,
          bottom: mobil || _tamEkran ? 0 : kenar + 76,
          left: mobil || _tamEkran ? 0 : null,
          top: mobil || _tamEkran ? 0 : null,
          child: IgnorePointer(
            ignoring: !_acik,
            child: AnimatedOpacity(
              duration: const Duration(milliseconds: 180),
              opacity: _acik ? 1 : 0,
              child: AnimatedSlide(
                duration: const Duration(milliseconds: 220),
                curve: Curves.easeOutCubic,
                offset: _acik ? Offset.zero : const Offset(0, 0.04),
                child: Material(
                  elevation: 18,
                  shadowColor: Colors.black45,
                  borderRadius: BorderRadius.circular(mobil || _tamEkran ? 0 : 18),
                  color: _tamEkran ? zemin : Colors.transparent,
                  child: SizedBox(
                    width: mobil || _tamEkran ? null : 420,
                    height: mobil || _tamEkran ? null : pencereYuksekligi,
                    child: AsistanSayfasi(
                      kompakt: !_tamEkran,
                      tamEkran: _tamEkran,
                      tamEkranDegistir: mobil ? null : () => setState(() => _tamEkran = !_tamEkran),
                      kapat: _kapat,
                      siparislerimeGit: () {
                        _kapat();
                        widget.siparislerimeGit();
                      },
                    ),
                  ),
                ),
              ),
            ),
          ),
        ),
      // ------------------------------------------------ karşılama balonu
      if (_tanitim && !_acik)
        Positioned(
          right: kenar,
          bottom: kenar + 80,
          child: _KarsilamaBalonu(
            ac: _ac,
            kapat: () => setState(() => _tanitim = false),
          ),
        ),
      // ------------------------------------------------ yüzen düğme
      if (!(_acik && (mobil || _tamEkran)))
        Positioned(
          right: kenar,
          bottom: kenar,
          child: AnimatedBuilder(
            animation: _nabiz,
            builder: (context, child) {
              final t = _nabiz.value;
              return SizedBox(
                width: 64,
                height: 64,
                child: Stack(clipBehavior: Clip.none, children: [
                  if (!_acik)
                    Positioned(
                      left: -13 * t,
                      top: -13 * t,
                      width: 64 + 26 * t,
                      height: 64 + 26 * t,
                      child: IgnorePointer(
                        child: DecoratedBox(
                          decoration:
                              BoxDecoration(shape: BoxShape.circle, color: vurgu.withValues(alpha: 0.35 * (1 - t))),
                        ),
                      ),
                    ),
                  child!,
                ]),
              );
            },
            child: Tooltip(
              message: _acik ? 'Sohbeti küçült' : 'Satış asistanıyla konuşun',
              child: Material(
                shape: const CircleBorder(),
                elevation: 8,
                color: Colors.transparent,
                child: InkWell(
                  customBorder: const CircleBorder(),
                  onTap: _acik ? _kapat : _ac,
                  child: Ink(
                    width: 64,
                    height: 64,
                    decoration: const BoxDecoration(
                      shape: BoxShape.circle,
                      gradient: LinearGradient(
                          colors: [Color(0xFFF59E0B), vurgu], begin: Alignment.topLeft, end: Alignment.bottomRight),
                    ),
                    child: Stack(clipBehavior: Clip.none, children: [
                      Center(
                        child: AnimatedSwitcher(
                          duration: const Duration(milliseconds: 200),
                          transitionBuilder: (c, a) => RotationTransition(turns: a, child: c),
                          child: Icon(_acik ? Icons.close : Icons.support_agent,
                              key: ValueKey(_acik), color: Colors.white, size: 30),
                        ),
                      ),
                      if (_okunmamis && !_acik)
                        Positioned(
                          right: 2,
                          top: 2,
                          child: Container(
                            width: 18,
                            height: 18,
                            alignment: Alignment.center,
                            decoration: BoxDecoration(
                              color: kirmizi,
                              shape: BoxShape.circle,
                              border: Border.all(color: Colors.white, width: 2),
                            ),
                            child: const Text('1',
                                style: TextStyle(color: Colors.white, fontSize: 9.5, fontWeight: FontWeight.w800)),
                          ),
                        ),
                    ]),
                  ),
                ),
              ),
            ),
          ),
        ),
    ]);
  }
}

class _KarsilamaBalonu extends StatelessWidget {
  const _KarsilamaBalonu({required this.ac, required this.kapat});
  final VoidCallback ac;
  final VoidCallback kapat;

  @override
  Widget build(BuildContext context) {
    return TweenAnimationBuilder<double>(
      tween: Tween(begin: 0, end: 1),
      duration: const Duration(milliseconds: 350),
      curve: Curves.easeOutBack,
      builder: (context, k, child) => Transform.scale(
        scale: 0.85 + 0.15 * k,
        alignment: Alignment.bottomRight,
        child: Opacity(opacity: k.clamp(0.0, 1.0), child: child),
      ),
      child: Material(
        elevation: 10,
        shadowColor: Colors.black26,
        borderRadius: const BorderRadius.only(
          topLeft: Radius.circular(16),
          topRight: Radius.circular(16),
          bottomLeft: Radius.circular(16),
          bottomRight: Radius.circular(4),
        ),
        color: Colors.white,
        child: InkWell(
          onTap: ac,
          borderRadius: BorderRadius.circular(16),
          child: Container(
            width: 290,
            padding: const EdgeInsets.fromLTRB(14, 12, 6, 14),
            child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Container(
                padding: const EdgeInsets.all(7),
                decoration: BoxDecoration(color: vurgu.withValues(alpha: 0.12), shape: BoxShape.circle),
                child: const Icon(Icons.support_agent, color: vurgu, size: 20),
              ),
              const SizedBox(width: 10),
              const Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text('Merhaba 👋', style: TextStyle(fontWeight: FontWeight.w800, color: lacivert)),
                  SizedBox(height: 3),
                  Text(
                    'Size en uygun yastık, yorgan ya da nevresimi birlikte bulalım. İsterseniz siparişinizi de buradan, '
                    'sesli onayla verebilirsiniz.',
                    style: TextStyle(fontSize: 12.5, color: gri, height: 1.35),
                  ),
                  SizedBox(height: 8),
                  Text('Sohbeti başlat →', style: TextStyle(color: vurgu, fontWeight: FontWeight.w700, fontSize: 12.5)),
                ]),
              ),
              InkWell(
                onTap: kapat,
                borderRadius: BorderRadius.circular(12),
                child: const Padding(padding: EdgeInsets.all(4), child: Icon(Icons.close, size: 16, color: gri)),
              ),
            ]),
          ),
        ),
      ),
    );
  }
}
