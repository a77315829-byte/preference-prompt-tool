import React, { useState } from 'react';

const FAQItem: React.FC = () => {
  const [isOpen, setIsOpen] = useState(false);

  const toggleAnswer = () => {
    setIsOpen(!isOpen);
  };

  return (
    <div>
      <h3>배송은 얼마나 걸리나요?</h3>
      <button 
        onClick={toggleAnswer} 
        aria-expanded={isOpen}
      >
        {isOpen ? '답변 닫기' : '답변 보기'}
      </button>
      {isOpen && (
        <p>배송은 2~3일 걸립니다.</p>
      )}
    </div>
  );
};

export default FAQItem;
