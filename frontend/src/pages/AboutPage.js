// src/pages/AboutPage.js
import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import "./AboutPage.css";
import { getAbout } from "../api";

function AboutPage() {
  const [aboutData, setAboutData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [logoutOpen, setLogoutOpen] = useState(false);
  const [visibleSections, setVisibleSections] = useState(new Set());
  const [useHorizontalScroll, setUseHorizontalScroll] = useState(false);
  const navigate = useNavigate();

  // Static team data as fallback
  const staticTeamData = {
    team_name: "Team 27",
    project: "RiceGuard",
    course: "CPE025 & CPE026 - Software Design & Emerging Technologies 3",
    description: "RiceGuard is a multi-platform project for detecting rice leaf diseases. The FastAPI backend, React web portal, and Expo mobile companion reuse a shared TensorFlow model and MongoDB Atlas persistence. Our system handles classification, JWT authentication, upload storage, and scan history with treatment recommendations.",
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
      { name: "React", category: "Frontend" },
      { name: "TensorFlow", category: "ML/AI" },
      { name: "MongoDB Atlas", category: "Database" },
      { name: "Expo", category: "Mobile" },
      { name: "JWT Auth", category: "Security" },
      { name: "Uvicorn", category: "Backend" },
      { name: "React Native", category: "Mobile" }
    ],
    disease_classes: [
      "Bacterial Leaf Blight",
      "Brown Spot",
      "Leaf Smut",
      "Sheath Blight",
      "Tungro",
      "Rice Blast"
    ]
  };

  // Intersection Observer for scroll animations
  useEffect(() => {
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            setVisibleSections((prev) => new Set(prev).add(entry.target.id));
          }
        });
      },
      { threshold: 0.1 }
    );

    const sections = document.querySelectorAll('.animate-section');
    sections.forEach((section) => observer.observe(section));

    return () => {
      sections.forEach((section) => observer.unobserve(section));
    };
  }, []);

  // Responsive behavior for team section
  useEffect(() => {
    const checkScreenWidth = () => {
      setUseHorizontalScroll(window.innerWidth < 480);
    };

    checkScreenWidth();

    const handleResize = () => {
      checkScreenWidth();
    };

    window.addEventListener('resize', handleResize);
    return () => window.removeEventListener('resize', handleResize);
  }, []);

  // Load about data
  useEffect(() => {
    const token = localStorage.getItem("token");
    if (!token) {
      navigate("/");
      return;
    }
    setLoading(true);
    getAbout(token)
      .then((data) => setAboutData(data))
      .catch((err) => {
        console.error("Error fetching about data:", err);
        // Use static data as fallback
        setAboutData(staticTeamData);
      })
      .finally(() => setLoading(false));
  }, [navigate]);

  // Use API data or fallback to static data
  const displayData = aboutData || staticTeamData;

  if (loading) {
    return (
      <div className="about-page">
        <img
          src={`${process.env.PUBLIC_URL}/bg.jpg`}
          alt="Background"
          className="bg-image"
          style={{
            position: 'fixed',
            top: 0,
            left: 0,
            width: '100%',
            height: '100%',
            objectFit: 'cover',
            zIndex: -1
          }}
        />
        <div className="about-header">
          <div className="logo-section">
            <img
              src={`${process.env.PUBLIC_URL}/logo.png`}
              alt="Rice Guard Logo"
              className="about-logo"
            />
          </div>
          <nav className="nav-links">
            <button onClick={() => setLogoutOpen(true)}>Log Out</button>
            <button onClick={() => navigate("/scan")}>Scan</button>
            <button onClick={() => navigate("/history")}>History</button>
            <button className="active">About Us</button>
          </nav>
        </div>
        <div className="loading-container">
          <p className="loading">Loading about information…</p>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="about-page">
        <img
          src={`${process.env.PUBLIC_URL}/bg.jpg`}
          alt="Background"
          className="bg-image"
          style={{
            position: 'fixed',
            top: 0,
            left: 0,
            width: '100%',
            height: '100%',
            objectFit: 'cover',
            zIndex: -1
          }}
        />
        <div className="about-header">
          <div className="logo-section">
            <img
              src={`${process.env.PUBLIC_URL}/logo.png`}
              alt="Rice Guard Logo"
              className="about-logo"
            />
          </div>
          <nav className="nav-links">
            <button onClick={() => setLogoutOpen(true)}>Log Out</button>
            <button onClick={() => navigate("/scan")}>Scan</button>
            <button onClick={() => navigate("/history")}>History</button>
            <button className="active">About Us</button>
          </nav>
        </div>
        <div className="error-container">
          <p className="error">Error: {error}</p>
          <button onClick={() => window.location.reload()}>Try Again</button>
        </div>
      </div>
    );
  }

  return (
    <div className="about-page">
      <img
        src={`${process.env.PUBLIC_URL}/bg.jpg`}
        alt="Background"
        className="bg-image"
        style={{
          position: 'fixed',
          top: 0,
          left: 0,
          width: '100%',
          height: '100%',
          objectFit: 'cover',
          zIndex: -1
        }}
      />

      <div className="about-page-container">
        <div className="about-header">
          <div className="logo-section">
            <img
              src={`${process.env.PUBLIC_URL}/logo.png`}
              alt="Rice Guard Logo"
              className="about-logo"
            />
          </div>
          <nav className="nav-links">
            <button onClick={() => setLogoutOpen(true)}>Log Out</button>
            <button onClick={() => navigate("/scan")}>Scan</button>
            <button onClick={() => navigate("/history")}>History</button>
            <button className="active">About Us</button>
          </nav>
        </div>

        <div className="about-content scrollable-content">
        {/* Hero Section */}
        <div
          id="hero"
          className={`about-hero animate-section ${visibleSections.has('hero') ? 'visible' : ''}`}
        >
          <h1 className="team-name">{displayData.team_name}</h1>
          <p className="project-name">{displayData.project}</p>
          <p className="course-info">{displayData.course}</p>
          <div className="hero-divider">
            <span className="divider-line"></span>
            <span className="divider-icon">🌾</span>
            <span className="divider-line"></span>
          </div>
        </div>

        {/* Project Description Section */}
        <div
          id="description"
          className={`description-section animate-section ${visibleSections.has('description') ? 'visible' : ''}`}
        >
          <h2 className="section-title">About RiceGuard</h2>
          <p className="project-description">
            {displayData.description}
          </p>
        </div>

        {/* Tech Stack Section */}
        <div
          id="tech-stack"
          className={`tech-stack-section animate-section ${visibleSections.has('tech-stack') ? 'visible' : ''}`}
        >
          <h2 className="section-title">Technology Stack</h2>
          <div className="tech-grid">
            {displayData.tech_stack?.map((tech, index) => (
              <div key={index} className="tech-card">
                <div className="tech-icon">⚡</div>
                <h3 className="tech-name">{tech.name}</h3>
                <p className="tech-category">{tech.category}</p>
              </div>
            ))}
          </div>
        </div>

        {/* Team Section */}
        <div
          id="team"
          className={`team-section animate-section ${visibleSections.has('team') ? 'visible' : ''}`}
        >
          <h2 className="section-title">Meet Our Team</h2>
          <div className={`team-grid ${useHorizontalScroll ? 'scrollable' : ''}`}>
            {displayData.members?.map((member, index) => {
              const imageSlug = member.imageSlug || member.name.toLowerCase().replace(/\s+/g, '_');
              const placeholderPath = `${process.env.PUBLIC_URL}/team/placeholders/${imageSlug}.svg`;
              const initials = member.name.split(' ').map(n => n[0]).join('');
              
              return (
                <div key={index} className="team-card">
                  <div className="member-avatar">
                    <img 
                      src={placeholderPath}
                      alt={member.name}
                      role="img"
                      aria-label={`Photo placeholder: ${member.name}`}
                      className="avatar-image"
                      onError={(e) => {
                        // Fallback to initials if SVG fails
                        e.target.style.display = 'none';
                        const placeholder = e.target.nextSibling;
                        if (placeholder) placeholder.style.display = 'flex';
                      }}
                    />
                    <div className="avatar-placeholder" style={{ display: 'none' }}>
                      {initials}
                    </div>
                  </div>
                  <div className="member-info">
                    <h3 className="member-name">{member.name}</h3>
                    <div className="member-role-badge">
                      {member.role}
                    </div>
                    <p className="member-contribution">{member.contribution}</p>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Disease Classes Section */}
        <div
          id="diseases"
          className={`diseases-section animate-section ${visibleSections.has('diseases') ? 'visible' : ''}`}
        >
          <h2 className="section-title">Detectable Rice Diseases</h2>
          <div className="diseases-grid">
            {displayData.disease_classes?.map((disease, index) => (
              <div key={index} className="disease-card">
                <div className="disease-icon">🔬</div>
                <h3 className="disease-name">{disease}</h3>
              </div>
            ))}
          </div>
        </div>

        {/* Footer Section */}
        <div className="footer-section">
          <p className="footer-text">
            © 2024 {displayData.team_name} - {displayData.project}
          </p>
          <p className="footer-subtext">
            Academic Capstone Project - Advisers: Engr. Neal Barton James Matira & Engr. Robin Valenzuela
          </p>
        </div>
      </div>
      </div>

      {logoutOpen && (
        <div className="modal-backdrop" onClick={() => setLogoutOpen(false)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <h2>Log out</h2>
            <p>Are you sure you want to log out?</p>
            <div className="modal-actions">
              <button
                className="btn-outline"
                type="button"
                onClick={() => setLogoutOpen(false)}
              >
                Cancel
              </button>
              <button
                className="btn-primary"
                type="button"
                onClick={() => {
                  setLogoutOpen(false);
                  localStorage.removeItem("token");
                  localStorage.removeItem("user");
                  navigate("/");
                }}
              >
                Log out
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default AboutPage;