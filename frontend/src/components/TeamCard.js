import React from 'react';

const TeamCard = ({ member, index }) => {
  // Generate initials from name
  const getInitials = (name) => {
    return name
      .split(' ')
      .map(word => word[0])
      .join('')
      .toUpperCase()
      .slice(0, 2); // Limit to 2 characters
  };

  // Get placeholder path based on imageSlug or generate from initials
  const getPlaceholderPath = (member) => {
    const initials = getInitials(member.name);
    return `${process.env.PUBLIC_URL}/team/placeholders/${initials}.svg`;
  };

  const initials = getInitials(member.name);
  const placeholderPath = getPlaceholderPath(member);

  return (
    <div className="team-card" role="article" aria-labelledby={`member-name-${index}`}>
      <div className="member-avatar">
        <img
          src={placeholderPath}
          alt={`${member.name} - ${member.role}`}
          className="avatar-image"
          onError={(e) => {
            // Fallback to text initials if SVG fails to load
            e.target.style.display = 'none';
            const fallback = e.target.nextSibling;
            if (fallback) fallback.style.display = 'flex';
          }}
        />
        <div className="avatar-fallback" style={{ display: 'none' }}>
          {initials}
        </div>
      </div>
      <div className="member-info">
        <h3 className="member-name" id={`member-name-${index}`}>
          {member.name}
        </h3>
        <div className="member-role-badge" role="status" aria-label={`Role: ${member.role}`}>
          {member.role}
        </div>
        <p className="member-contribution">
          {member.contribution}
        </p>
      </div>
    </div>
  );
};

export default TeamCard;