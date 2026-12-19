import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../../core/theme/app_tokens.dart';
import '../../../core/widgets/fl_widgets.dart';
import '../../state/app_state.dart';

class ProfileScreen extends StatelessWidget {
  const ProfileScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final state = context.watch<AppState>();
    final fl = context.fl;
    final tasks = state.compliance?.tasks ?? const [];
    final endorsements = state.compliance?.endorsements ?? const [];

    return Scaffold(
      appBar: AppBar(title: const Text('Profile & Compliance')),
      body: RefreshIndicator(
        color: fl.ink,
        backgroundColor: fl.lime,
        onRefresh: () => state.refreshCompliance(sync: true),
        child: ListView(
          padding: const EdgeInsets.fromLTRB(20, 8, 20, 108),
          children: [
            FlCard(
              child: Row(
                children: [
                  CircleAvatar(
                    radius: 24,
                    backgroundColor: fl.lime,
                    child: Text(
                      state.userName.isNotEmpty
                          ? state.userName[0].toUpperCase()
                          : 'F',
                      style: TextStyle(
                        color: fl.onLime,
                        fontWeight: FontWeight.w800,
                        fontSize: 18,
                      ),
                    ),
                  ),
                  const SizedBox(width: 14),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          state.userName,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(
                            fontSize: 16,
                            fontWeight: FontWeight.w800,
                            color: fl.ink,
                          ),
                        ),
                        const SizedBox(height: 2),
                        Text(
                          state.userEmail,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(fontSize: 12, color: fl.muted),
                        ),
                        if (state.onboarding?.accountType != null ||
                            state.onboarding?.country != null) ...[
                          const SizedBox(height: 2),
                          Text(
                            [
                              if (state.onboarding?.accountType != null)
                                '${state.onboarding!.accountType![0].toUpperCase()}${state.onboarding!.accountType!.substring(1)}',
                              if (state.onboarding?.country != null)
                                state.onboarding!.country!.toUpperCase(),
                            ].join(' • '),
                            style: TextStyle(
                              fontSize: 11,
                              fontWeight: FontWeight.w600,
                              color: fl.moss,
                            ),
                          ),
                        ],
                      ],
                    ),
                  ),
                  const SizedBox(width: 8),
                  StatusBadge(
                    status: state.onboarding?.kycStatus ?? 'not_started',
                  ),
                ],
              ),
            ),
            const SizedBox(height: 22),

            Text(
              'Verification & RFIs',
              style: TextStyle(
                fontSize: 16,
                fontWeight: FontWeight.w700,
                color: fl.ink,
              ),
            ),
            const SizedBox(height: 10),
            if (tasks.isEmpty)
              FlCard(
                child: Row(
                  children: [
                    Icon(Icons.verified_user_outlined, color: fl.success),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Text(
                        'All compliance checks and RFIs are up to date.',
                        style: TextStyle(color: fl.muted, fontSize: 13),
                      ),
                    ),
                  ],
                ),
              )
            else
              for (final task in tasks) ...[
                FlCard(
                  child: Row(
                    children: [
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              task.presetCode ?? task.kind,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              style: TextStyle(
                                fontWeight: FontWeight.w700,
                                color: fl.ink,
                              ),
                            ),
                            const SizedBox(height: 4),
                            StatusBadge(status: task.status),
                          ],
                        ),
                      ),
                      if (task.status == 'pending' ||
                          task.status == 'incomplete' ||
                          task.status == 'action_required')
                        FlPillButton(
                          label: 'Respond',
                          onPressed: () async {
                            try {
                              final url = task.informationRequestId != null
                                  ? await state.api.getRfiLink(
                                      task.informationRequestId!,
                                    )
                                  : await state.api.getSubmissionLink(
                                      task.submissionId,
                                    );
                              if (url != null && url.isNotEmpty) {
                                await launchUrl(
                                  Uri.parse(url),
                                  mode: LaunchMode.inAppBrowserView,
                                );
                              }
                            } catch (e) {
                              if (context.mounted) {
                                ScaffoldMessenger.of(context).showSnackBar(
                                  SnackBar(content: Text(e.toString())),
                                );
                              }
                            }
                          },
                        ),
                    ],
                  ),
                ),
                const SizedBox(height: 10),
              ],

            if (endorsements.isNotEmpty) ...[
              const SizedBox(height: 14),
              Text(
                'Rail Endorsements',
                style: TextStyle(
                  fontSize: 16,
                  fontWeight: FontWeight.w700,
                  color: fl.ink,
                ),
              ),
              const SizedBox(height: 10),
              FlCard(
                padding: const EdgeInsets.symmetric(vertical: 6),
                child: Column(
                  children: [
                    for (var i = 0; i < endorsements.length; i++) ...[
                      ListTile(
                        title: Text(
                          endorsements[i].code,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(
                            fontWeight: FontWeight.w600,
                            color: fl.ink,
                          ),
                        ),
                        trailing: StatusBadge(status: endorsements[i].status),
                      ),
                      if (i < endorsements.length - 1) const Divider(),
                    ],
                  ],
                ),
              ),
            ],

            const SizedBox(height: 22),
            Text(
              'Preferences',
              style: TextStyle(
                fontSize: 16,
                fontWeight: FontWeight.w700,
                color: fl.ink,
              ),
            ),
            const SizedBox(height: 10),
            FlCard(
              padding: EdgeInsets.zero,
              child: Column(
                children: [
                  SwitchListTile(
                    secondary: Icon(
                      state.themeMode == ThemeMode.dark
                          ? Icons.dark_mode_outlined
                          : Icons.light_mode_outlined,
                      color: fl.ink,
                    ),
                    title: Text(
                      'Dark Mode',
                      style: TextStyle(
                        fontWeight: FontWeight.w600,
                        color: fl.ink,
                      ),
                    ),
                    value: state.themeMode == ThemeMode.dark,
                    onChanged: (_) => state.toggleThemeMode(),
                  ),
                  const Divider(),
                  ListTile(
                    leading: Icon(Icons.logout_rounded, color: fl.danger),
                    title: Text(
                      'Sign Out',
                      style: TextStyle(
                        fontWeight: FontWeight.w700,
                        color: fl.danger,
                      ),
                    ),
                    onTap: () async {
                      final confirm = await showFlConfirmDialog(
                        context: context,
                        icon: Icons.logout_rounded,
                        title: 'Sign out?',
                        message: 'You will need to sign in again to access your F&L treasury account.',
                        confirmLabel: 'Sign Out',
                        destructive: true,
                      );
                      if (confirm) {
                        await state.signOut();
                      }
                    },
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
