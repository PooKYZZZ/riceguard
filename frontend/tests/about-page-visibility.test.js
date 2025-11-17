const { test, expect } = require('@playwright/test');

test.describe('AboutPage Team Cards Visibility', () => {
  test.beforeEach(async ({ page }) => {
    // Mock authentication token to bypass login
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
          description: "Test description for team cards visibility validation.",
          members: [
            {
              name: "Mark Angelo Aquino",
              role: "Team Lead",
              contribution: "Project coordination, architecture design, and system integration",
              imageSlug: "mark_aquino"
            },
            {
              name: "Faron Jabez Nonan",
              role: "Frontend Developer",
              contribution: "React web interface, UI/UX design, and user experience",
              imageSlug: "faron_nonan"
            },
            {
              name: "Froilan Gayao",
              role: "Backend Developer",
              contribution: "FastAPI development, database design, and API implementation",
              imageSlug: "froilan_gayao"
            },
            {
              name: "Eugene Dela Cruz",
              role: "ML Engineer",
              contribution: "TensorFlow model development, training, and deployment",
              imageSlug: "eugene_delacruz"
            }
          ],
          tech_stack: [
            { name: "FastAPI", category: "Backend" },
            { name: "React", category: "Frontend" }
          ],
          disease_classes: [
            "Bacterial Leaf Blight",
            "Brown Spot",
            "Leaf Smut",
            "Sheath Blight",
            "Tungro",
            "Rice Blast"
          ]
        })
      });
    });

    // Navigate to the about page
    await page.goto('http://localhost:3001/about');
  });

  test('team cards are visible at 100% zoom on desktop viewport', async ({ page }) => {
    // Set viewport to desktop size (1366x768 as mentioned in requirements)
    await page.setViewportSize({ width: 1366, height: 768 });

    // Wait for page to load
    await page.waitForLoadState('networkidle');

    // Wait for team section to be visible and scroll animations to complete
    await page.waitForSelector('#team', { state: 'visible', timeout: 10000 });

    // Wait a bit for scroll animations
    await page.waitForTimeout(1000);

    // Scroll down to team section to ensure it's in view
    await page.locator('#team').scrollIntoViewIfNeeded();
    await page.waitForTimeout(500);

    // Check that team cards exist and are visible
    const teamCards = page.locator('.team-card');
    await expect(teamCards).toHaveCount(4, { timeout: 10000 });

    // Check that each team card is visible
    for (let i = 0; i < 4; i++) {
      const card = teamCards.nth(i);
      await expect(card).toBeVisible();

      // Check that key elements within each card are visible
      await expect(card.locator('.member-name')).toBeVisible();
      await expect(card.locator('.member-role-badge')).toBeVisible();
      await expect(card.locator('.member-contribution')).toBeVisible();
      
      // Check that avatar placeholder or image is visible
      const avatarContainer = card.locator('.member-avatar');
      await expect(avatarContainer).toBeVisible();
      
      // Check for either avatar image or placeholder
      const hasImage = await avatarContainer.locator('.avatar-image').count() > 0;
      const hasPlaceholder = await avatarContainer.locator('.avatar-placeholder').count() > 0;
      expect(hasImage || hasPlaceholder).toBeTruthy();
    }

    // Take a screenshot for verification
    await page.screenshot({
      path: 'test-results/team-cards-desktop-100pct.png',
      fullPage: false
    });
  });

  test('team cards are visible at 100% zoom on mobile viewport', async ({ page }) => {
    // Set viewport to mobile size (375x812 as mentioned in requirements)
    await page.setViewportSize({ width: 375, height: 812 });

    // Wait for page to load
    await page.waitForLoadState('networkidle');

    // Wait for team section to be visible
    await page.waitForSelector('#team', { state: 'visible', timeout: 10000 });

    // Scroll down to team section
    await page.locator('#team').scrollIntoViewIfNeeded();
    await page.waitForTimeout(500);

    // Check that team cards exist (may be in scrollable container on mobile)
    const teamCards = page.locator('.team-card');
    const cardCount = await teamCards.count();

    // Should have at least some team cards visible
    expect(cardCount).toBeGreaterThan(0);

    // Check that the first card is fully visible
    const firstCard = teamCards.first();
    await expect(firstCard).toBeVisible();
    await expect(firstCard.locator('.member-name')).toBeVisible();

    // Take a screenshot for verification
    await page.screenshot({
      path: 'test-results/team-cards-mobile-100pct.png',
      fullPage: false
    });
  });

  test('hero section does not take excessive space', async ({ page }) => {
    // Set viewport to desktop size
    await page.setViewportSize({ width: 1366, height: 768 });

    // Wait for page to load
    await page.waitForLoadState('networkidle');

    // Get the hero section
    const heroSection = page.locator('.about-hero');
    await expect(heroSection).toBeVisible();

    // Check that hero section has reasonable height (not taking entire viewport)
    const heroBox = await heroSection.boundingBox();
    expect(heroBox.height).toBeLessThan(500); // Should be less than 500px on desktop

    // Check that team section is accessible after hero
    const teamSection = page.locator('#team');
    await teamSection.scrollIntoViewIfNeeded();
    await expect(teamSection).toBeVisible();
  });
});