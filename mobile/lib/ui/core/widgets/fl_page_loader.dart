import 'package:material_ui/material_ui.dart';
import 'package:google_fonts/google_fonts.dart';

class FlPageLoader extends StatefulWidget {
  const FlPageLoader({super.key, this.message = 'Securing your workspace…'});

  final String message;

  @override
  State<FlPageLoader> createState() => _FlPageLoaderState();
}

class _FlPageLoaderState extends State<FlPageLoader> with SingleTickerProviderStateMixin {
  late final AnimationController _controller;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(vsync: this, duration: const Duration(milliseconds: 1150))
      ..repeat();
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: const Color(0xFF163300),
      body: Container(
        width: double.infinity,
        decoration: const BoxDecoration(
          gradient: RadialGradient(
            center: Alignment(0, -0.1),
            radius: 0.75,
            colors: [Color(0x249FE870), Color(0x00163300)],
          ),
        ),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Row(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.center,
              children: [
                Text.rich(
                  TextSpan(
                    style: GoogleFonts.inter(
                      fontSize: 44,
                      fontWeight: FontWeight.w900,
                      letterSpacing: -1.2,
                      height: 1,
                    ),
                    children: const [
                      TextSpan(
                        text: 'F',
                        style: TextStyle(color: Color(0xFFE9F5DF)),
                      ),
                      TextSpan(
                        text: '&',
                        style: TextStyle(color: Color(0xFF9FE870)),
                      ),
                      TextSpan(
                        text: 'L',
                        style: TextStyle(color: Color(0xFFE9F5DF)),
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: 10),
                ScaleTransition(
                  scale: Tween<double>(
                    begin: 0.88,
                    end: 1.28,
                  ).animate(CurvedAnimation(parent: _controller, curve: Curves.easeInOut)),
                  child: Container(
                    width: 12,
                    height: 12,
                    decoration: const BoxDecoration(
                      color: Color(0xFF9FE870),
                      shape: BoxShape.circle,
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 22),
            ClipRRect(
              borderRadius: BorderRadius.circular(999),
              child: SizedBox(
                width: 120,
                height: 4,
                child: Stack(
                  children: [
                    Container(color: const Color(0xFF33461F)),
                    AnimatedBuilder(
                      animation: _controller,
                      builder: (context, _) {
                        return Align(
                          alignment: Alignment(-1.8 + (_controller.value * 3.6), 0),
                          child: Container(
                            width: 56,
                            height: 4,
                            decoration: BoxDecoration(
                              color: const Color(0xFF9FE870),
                              borderRadius: BorderRadius.circular(999),
                            ),
                          ),
                        );
                      },
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 14),
            Text(
              widget.message,
              style: GoogleFonts.inter(
                fontSize: 12,
                fontWeight: FontWeight.w600,
                color: const Color(0xFFA9BCA0),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
