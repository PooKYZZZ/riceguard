const { test, expect } = require('@playwright/test');

test.describe('About Page - Avatar and Placeholder Functionality', () => {
  test.beforeEach(async ({ page }) => {
    // Mock authentication to bypass login
    await page.addInitScript(() => {
      window.localStorage.setItem('token', 'mock-test-token');
      window.localStorage.setItem('user', JSON.stringify({
        name: 'Test User',
        email: 'test@example.com'
      }));
    });

    // Mock API calls to prevent network errors
    await page.route('**/api/**', async route => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          team_name: "Team 27",
          project: "RiceGuard",
          course: "CPE025 & CPE026 - Software Design & Emerging Technologies 3",
          description: "Test description for avatar and placeholder validation.",
          members: [
            {
              name: "Mark Angelo Aquino",
              role: "Team Lead",
              contribution: "Project coordination, architecture design, and system integration"
            },
            {
              name: "Faron Jabez Nonan",
              role: "Frontend Developer",
              contribution: "React web interface, UI/UX design, and user experience"
            },
            {
              name: "Froilan Gayao",
              role: "Backend Developer",
              contribution: "FastAPI development, database design, and API implementation"
            },
            {
              name: "Eugene Dela Cruz",
              role: "ML Engineer",
              contribution: "TensorFlow model development, training, and deployment"
            }
          ],
          tech_stack: [],
          disease_classes: []
        })
      });
    });
  });

  test('should display team cards with avatar placeholders at desktop viewport (1366x768)', async ({ page }) => {
    // Set exact desktop viewport as specified
    await page.setViewportSize({ width: 1366, height: 768 });

    // Navigate to about page
    await page.goto('http://localhost:3000/about');

    // Wait for page to load
    await page.waitForLoadState('networkidle');

    // Wait for team section to be visible
    await page.waitForSelector('#team', { state: 'visible', timeout: 10000 });

    // Scroll to team section to ensure it's in view
    await page.locator('#team').scrollIntoViewIfNeeded();
    await page.waitForTimeout(1000); // Allow animations to complete

    // Check that all 4 team cards are present
    const teamCards = page.locator('.team-card');
    await expect(teamCards).toHaveCount(4);

    // Check that each team card has avatar images
    const avatarImages = page.locator('.avatar-image');
    await expect(avatarImages).toHaveCount(4);

    // Verify placeholder avatars are loaded (SVG files)
    for (let i = 0; i < 4; i++) {
      const avatar = avatarImages.nth(i);
      await expect(avatar).toBeVisible();

      // Check that src points to placeholder SVG
      const src = await avatar.getAttribute('src');
      expect(src).toContain('/team/placeholders/');
      expect(src).toContain('.svg');

      // Verify proper alt text for accessibility
      const altText = await avatar.getAttribute('alt');
      expect(altText).toBeTruthy();
      expect(altText).toMatch(/(Team Lead|Frontend Developer|Backend Developer|ML Engineer)/);
    }

    // Check team member names are present
    const memberNames = page.locator('.member-name');
    await expect(memberNames).toHaveCount(4);

    const expectedNames = [
      'Mark Angelo Aquino',
      'Faron Jabez Nonan',
      'Froilan Gayao',
      'Eugene Dela Cruz'
    ];

    for (let i = 0; i < expectedNames.length; i++) {
      await expect(memberNames.nth(i)).toContainText(expectedNames[i]);
    }

    // Check role badges are present and accessible
    const roleBadges = page.locator('.member-role-badge');
    await expect(roleBadges).toHaveCount(4);

    for (let i = 0; i < 4; i++) {
      await expect(roleBadges.nth(i)).toBeVisible();
      const ariaLabel = await roleBadges.nth(i).getAttribute('aria-label');
      expect(ariaLabel).toMatch(/Role: (Team Lead|Frontend Developer|Backend Developer|ML Engineer)/);
    }

    // Verify responsive avatar sizing using clamp() - check that avatars have reasonable size
    const firstAvatar = avatarImages.first();
    const avatarBox = await firstAvatar.boundingBox();
    expect(avatarBox.width).toBeGreaterThan(40); // Should be larger than minimum clamp
    expect(avatarBox.width).toBeLessThan(80);    // Should be smaller than maximum clamp
    expect(avatarBox.width).toBe(avatarBox.height); // Should be circular

    // Take screenshot for visual verification
    await page.screenshot({
      path: 'test-results/aboutpage-desktop-1366x768.png',
      fullPage: false
    });
  });

  test('should handle avatar fallback gracefully if SVG fails to load', async ({ page }) => {
    await page.setViewportSize({ width: 1366, height: 768 });
    await page.goto('http://localhost:3000/about');

    // Wait for team section
    await page.waitForSelector('#team', { state: 'visible' });
    await page.locator('#team').scrollIntoViewIfNeeded();
    await page.waitForTimeout(1000);

    // Mock network error for avatar images to test fallback
    await page.route('**/team/placeholders/*.svg', async route => {
      await route.abort('failed');
    });

    // Reload page to trigger fallback
    await page.reload();
    await page.waitForSelector('#team', { state: 'visible' });

    // Check that fallback placeholders are shown
    const fallbackPlaceholders = page.locator('.avatar-fallback');
    await expect(fallbackPlaceholders).toHaveCount(4);

    // Verify fallback displays initials
    for (let i = 0; i < 4; i++) {
      await expect(fallbackPlaceholders.nth(i)).toBeVisible();
      const initials = await fallbackPlaceholders.nth(i).textContent();
      expect(initials).toMatch(/^[A-Z]{1,2}$/); // Should be 1-2 uppercase letters
    }
  });

  test('should maintain responsive layout at mobile viewport', async ({ page }) => {
    // Set mobile viewport
    await page.setViewportSize({ width: 375, height: 812 });

    await page.goto('http://localhost:3000/about');
    await page.waitForSelector('#team', { state: 'visible' });
    await page.locator('#team').scrollIntoViewIfNeeded();

    // Check team grid is responsive (should be 2 columns on mobile)
    const teamGrid = page.locator('.team-grid');
    await expect(teamGrid).toBeVisible();

    // Verify all team cards are still present
    const teamCards = page.locator('.team-card');
    await expect(teamCards).toHaveCount(4);

    // Check avatars scale appropriately on mobile
    const avatarImages = page.locator('.avatar-image');
    await expect(avatarImages).toHaveCount(4);

    const firstAvatar = avatarImages.first();
    const avatarBox = await firstAvatar.boundingBox();
    expect(avatarBox.width).toBeGreaterThan(30); // Should still be visible on mobile
    expect(avatarBox.width).toBeLessThan(100);   // But not too large

    // Take mobile screenshot
    await page.screenshot({
      path: 'test-results/aboutpage-mobile-375x812.png',
      fullPage: false
    });
  });
});